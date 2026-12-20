import pytest
from os_healer.core.collector import LockRegistry
from os_healer.core.graph_engine import DependencyGraphEngine
from os_healer.core.detector import AnomalyDetector
from os_healer.models.telemetry import SystemMetrics, ProcessTelemetry
from os_healer.models.anomaly import AnomalyType, SeverityLevel


def test_deadlock_anomaly_detection():
    lock_reg = LockRegistry()
    graph_eng = DependencyGraphEngine()
    detector = AnomalyDetector(graph_engine=graph_eng, lock_registry=lock_reg)

    p1 = ProcessTelemetry(pid=201, name="proc_a")
    p2 = ProcessTelemetry(pid=202, name="proc_b")

    lock_reg.acquire_lock("mutex_x", 201)
    lock_reg.request_lock("mutex_y", 201)
    lock_reg.acquire_lock("mutex_y", 202)
    lock_reg.request_lock("mutex_x", 202)

    graph_eng.update_graph([p1, p2], lock_reg.get_all_locks())
    sys_metrics = SystemMetrics()

    events = detector.detect_anomalies(sys_metrics, [p1, p2])
    assert any(e.anomaly_type == AnomalyType.DEADLOCK for e in events)
    deadlock_event = next(e for e in events if e.anomaly_type == AnomalyType.DEADLOCK)
    assert deadlock_event.severity == SeverityLevel.CRITICAL
    assert set(deadlock_event.involved_pids) == {201, 202}


def test_rogue_cpu_anomaly():
    lock_reg = LockRegistry()
    graph_eng = DependencyGraphEngine()
    detector = AnomalyDetector(graph_engine=graph_eng, lock_registry=lock_reg)

    rogue = ProcessTelemetry(pid=500, name="crypto_miner", cpu_percent=92.0)
    normal = ProcessTelemetry(pid=501, name="web_server", cpu_percent=10.0)

    sys_metrics = SystemMetrics(cpu_total_percent=95.0)
    events = detector.detect_anomalies(sys_metrics, [rogue, normal])

    event_types = [e.anomaly_type for e in events]
    assert AnomalyType.CPU_STARVATION in event_types
    assert AnomalyType.ROGUE_PROCESS in event_types


def test_priority_inversion():
    lock_reg = LockRegistry()
    graph_eng = DependencyGraphEngine()
    detector = AnomalyDetector(graph_engine=graph_eng, lock_registry=lock_reg)

    low_prio = ProcessTelemetry(pid=601, name="low_task", nice=15)
    high_prio = ProcessTelemetry(pid=602, name="high_realtime", nice=-10)

    lock_reg.acquire_lock("shared_bus", 601)
    lock_reg.request_lock("shared_bus", 602)

    graph_eng.update_graph([low_prio, high_prio], lock_reg.get_all_locks())
    sys_metrics = SystemMetrics()

    events = detector.detect_anomalies(sys_metrics, [low_prio, high_prio])
    assert any(e.anomaly_type == AnomalyType.PRIORITY_INVERSION for e in events)
