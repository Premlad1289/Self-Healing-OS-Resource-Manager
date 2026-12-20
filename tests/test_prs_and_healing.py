import pytest
from os_healer.core.collector import TelemetryCollector, LockRegistry
from os_healer.core.graph_engine import DependencyGraphEngine
from os_healer.core.prs_engine import ProcessRecoveryScoreEngine
from os_healer.core.healer import SelfHealingDispatcher
from os_healer.models.telemetry import ProcessTelemetry, SystemMetrics
from os_healer.models.anomaly import AnomalyEvent, AnomalyType, SeverityLevel
from os_healer.models.recovery import RemediationActionType


def test_prs_spares_critical_orchestrator_in_deadlock():
    lock_reg = LockRegistry()
    collector = TelemetryCollector(lock_registry=lock_reg)
    graph_eng = DependencyGraphEngine()
    dispatcher = SelfHealingDispatcher(
        collector=collector,
        graph_engine=graph_eng,
        lock_registry=lock_reg,
        dry_run=True
    )

    # Process A: Critical Orchestrator (high uptime, 4 children, open sockets)
    proc_a = ProcessTelemetry(
        pid=100,
        name="k8s_orchestrator",
        cpu_percent=15.0,
        memory_rss_bytes=500 * 1024 * 1024,
        uptime_seconds=36000.0,
        cpu_time_accumulated=1200.0,
        children_pids=[101, 102, 103, 104],
        open_sockets=12,
        num_fds=45
    )
    # Child workers of A
    w1 = ProcessTelemetry(pid=101, ppid=100, name="worker_1")
    w2 = ProcessTelemetry(pid=102, ppid=100, name="worker_2")
    w3 = ProcessTelemetry(pid=103, ppid=100, name="worker_3")
    w4 = ProcessTelemetry(pid=104, ppid=100, name="worker_4")

    # Process B: Ephemeral Worker (short uptime, 0 children, 0 sockets)
    proc_b = ProcessTelemetry(
        pid=200,
        name="ephemeral_batch_job",
        cpu_percent=20.0,
        memory_rss_bytes=100 * 1024 * 1024,
        uptime_seconds=15.0,
        cpu_time_accumulated=5.0,
        children_pids=[],
        open_sockets=0,
        num_fds=3
    )

    collector.register_synthetic_process(proc_a)
    collector.register_synthetic_process(w1)
    collector.register_synthetic_process(w2)
    collector.register_synthetic_process(w3)
    collector.register_synthetic_process(w4)
    collector.register_synthetic_process(proc_b)

    # Mutual deadlock between Orchestrator and Ephemeral Worker
    lock_reg.acquire_lock("db_mutex", 100)
    lock_reg.request_lock("file_mutex", 100)

    lock_reg.acquire_lock("file_mutex", 200)
    lock_reg.request_lock("db_mutex", 200)

    procs = collector.collect_processes()
    locks = lock_reg.get_all_locks()
    graph_eng.update_graph(procs, locks)

    cycles = graph_eng.detect_deadlock_cycles()
    assert len(cycles) == 1

    anomaly = AnomalyEvent(
        anomaly_type=AnomalyType.DEADLOCK,
        severity=SeverityLevel.CRITICAL,
        description="Deadlock between Orchestrator and Batch Job",
        involved_pids=[100, 200],
        involved_resources=["db_mutex", "file_mutex"],
        cycle_paths=cycles
    )

    sys_metrics = SystemMetrics(ram_total_bytes=16 * 1024 * 1024 * 1024)

    # Execute remediation
    plan = dispatcher.execute_remediation(anomaly, procs, sys_metrics)

    # VERIFY: PRS must select Ephemeral Worker (PID 200), NOT the Orchestrator (PID 100)
    assert plan.selected_target is not None
    assert plan.selected_target.pid == 200, (
        f"Expected PID 200 to be selected, but PID {plan.selected_target.pid} was chosen!"
    )
    assert plan.selected_target.composite_prs > plan.evaluated_scores[1].composite_prs
    
    # Baseline comparison check
    assert "baseline_comparison" in plan.model_dump()
    comp = plan.baseline_comparison
    assert comp["prs_remediation"]["selected_pid"] == 200
    assert comp["prs_remediation"]["collateral_dependents_broken"] == 0


def test_prs_action_dispatch_and_lock_cleanup():
    lock_reg = LockRegistry()
    collector = TelemetryCollector(lock_registry=lock_reg)
    graph_eng = DependencyGraphEngine()
    dispatcher = SelfHealingDispatcher(
        collector=collector,
        graph_engine=graph_eng,
        lock_registry=lock_reg,
        dry_run=False
    )

    p1 = ProcessTelemetry(pid=301, name="rogue_worker", cpu_percent=88.0)
    collector.register_synthetic_process(p1)
    lock_reg.acquire_lock("lock_Z", 301)

    procs = collector.collect_processes()
    graph_eng.update_graph(procs, lock_reg.get_all_locks())

    anomaly = AnomalyEvent(
        anomaly_type=AnomalyType.ROGUE_PROCESS,
        severity=SeverityLevel.HIGH,
        description="Rogue CPU",
        involved_pids=[301]
    )
    sys_metrics = SystemMetrics()

    plan = dispatcher.execute_remediation(anomaly, procs, sys_metrics)
    assert plan.resolved is True
    assert plan.executed_actions[0].target_pid == 301
    assert plan.executed_actions[0].action_type == RemediationActionType.RENICE_LOW
