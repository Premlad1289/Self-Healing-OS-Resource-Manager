import pytest
from os_healer.core.collector import TelemetryCollector, LockRegistry
from os_healer.core.graph_engine import DependencyGraphEngine
from os_healer.models.telemetry import ProcessTelemetry


def test_system_and_process_collection():
    collector = TelemetryCollector()
    metrics = collector.collect_system_metrics()
    assert metrics.ram_total_bytes > 0
    assert 0.0 <= metrics.ram_percent <= 100.0

    procs = collector.collect_processes(limit=10)
    assert len(procs) > 0
    assert any(p.pid > 0 for p in procs)


def test_deadlock_cycle_detection():
    lock_reg = LockRegistry()
    collector = TelemetryCollector(lock_registry=lock_reg)
    engine = DependencyGraphEngine()

    # Create 3 synthetic processes in a circular deadlock
    # P1 holds L1, wants L2
    # P2 holds L2, wants L3
    # P3 holds L3, wants L1
    p1 = ProcessTelemetry(pid=1001, name="worker_1", cpu_percent=10.0, memory_rss_bytes=100*1024*1024)
    p2 = ProcessTelemetry(pid=1002, name="worker_2", cpu_percent=12.0, memory_rss_bytes=120*1024*1024)
    p3 = ProcessTelemetry(pid=1003, name="worker_3", cpu_percent=8.0, memory_rss_bytes=80*1024*1024)

    collector.register_synthetic_process(p1)
    collector.register_synthetic_process(p2)
    collector.register_synthetic_process(p3)

    # Acquire and request locks
    lock_reg.acquire_lock("lock_A", 1001)
    lock_reg.request_lock("lock_B", 1001)

    lock_reg.acquire_lock("lock_B", 1002)
    lock_reg.request_lock("lock_C", 1002)

    lock_reg.acquire_lock("lock_C", 1003)
    lock_reg.request_lock("lock_A", 1003)

    procs = collector.collect_processes()
    locks = lock_reg.get_all_locks()
    engine.update_graph(procs, locks)

    cycles = engine.detect_deadlock_cycles()
    assert len(cycles) >= 1
    # Check cycle contains all 3 PIDs
    cycle_pids = set(cycles[0])
    assert cycle_pids == {1001, 1002, 1003}

    # Verify participation count
    counts = engine.get_cycle_participation(cycles)
    assert counts[1001] == 1
    assert counts[1002] == 1
    assert counts[1003] == 1


def test_dependency_collateral_impact():
    engine = DependencyGraphEngine()
    # P10 is a master service that has child workers P11 and P12
    p10 = ProcessTelemetry(pid=10, name="master_server", children_pids=[11, 12])
    p11 = ProcessTelemetry(pid=11, ppid=10, name="child_worker_1")
    p12 = ProcessTelemetry(pid=12, ppid=10, name="child_worker_2")

    engine.update_graph([p10, p11, p12], [])
    count, penalty, deps = engine.compute_collateral_impact(10)
    assert count == 2
    assert set(deps) == {11, 12}
