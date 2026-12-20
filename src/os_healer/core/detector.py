"""
Multi-Anomaly Detection Engine.
Continuously analyzes telemetry and graph structures to detect:
1. Deadlocks (Circular Wait in Wait-For Graph)
2. CPU Starvation & Rogue CPU Hogs
3. Memory Pressure & OOM Thrashing
4. Disk I/O Saturation
5. Priority Inversion
"""

import time
from typing import List, Dict, Set, Optional
from ..models.telemetry import SystemMetrics, ProcessTelemetry
from ..models.anomaly import AnomalyEvent, AnomalyType, SeverityLevel
from .graph_engine import DependencyGraphEngine
from .collector import LockRegistry
from ..config import settings


class AnomalyDetector:
    """
    Evaluates system metrics, process states, and dependency graphs to trigger anomaly events.
    """
    def __init__(
        self,
        graph_engine: DependencyGraphEngine,
        lock_registry: LockRegistry
    ):
        self.graph_engine = graph_engine
        self.lock_registry = lock_registry
        self.active_anomalies: Dict[str, AnomalyEvent] = {}
        self.anomaly_history: List[AnomalyEvent] = []

    def detect_anomalies(
        self,
        system_metrics: SystemMetrics,
        processes: List[ProcessTelemetry]
    ) -> List[AnomalyEvent]:
        """
        Runs comprehensive checks and returns list of newly detected or persistent anomaly events.
        """
        detected: List[AnomalyEvent] = []
        proc_by_pid = {p.pid: p for p in processes}

        # 1. Deadlock Detection (Cycle detection in Wait-For Graph)
        deadlock_event = self._check_deadlocks(processes, proc_by_pid)
        if deadlock_event:
            detected.append(deadlock_event)

        # 2. CPU Starvation & Rogue Processes
        cpu_events = self._check_cpu_anomalies(system_metrics, processes)
        detected.extend(cpu_events)

        # 3. OOM Thrashing & Memory Pressure
        mem_event = self._check_memory_anomalies(system_metrics, processes)
        if mem_event:
            detected.append(mem_event)

        # 4. I/O Saturation
        io_event = self._check_io_saturation(system_metrics, processes)
        if io_event:
            detected.append(io_event)

        # 5. Priority Inversion
        inversion_event = self._check_priority_inversion(processes, proc_by_pid)
        if inversion_event:
            detected.append(inversion_event)

        # Update history
        for ev in detected:
            self.active_anomalies[ev.event_id] = ev
            self.anomaly_history.append(ev)
            if len(self.anomaly_history) > settings.MAX_HISTORY_ENTRIES:
                self.anomaly_history.pop(0)

        return detected

    def _check_deadlocks(
        self,
        processes: List[ProcessTelemetry],
        proc_by_pid: Dict[int, ProcessTelemetry]
    ) -> Optional[AnomalyEvent]:
        cycles = self.graph_engine.detect_deadlock_cycles()
        if not cycles:
            return None

        # Flatten involved PIDs and collect locks
        involved_pids: Set[int] = set()
        involved_resources: Set[str] = set()

        for cycle in cycles:
            for pid in cycle:
                involved_pids.add(pid)
                p = proc_by_pid.get(pid)
                if p:
                    involved_resources.update(p.locks_held)
                    involved_resources.update(p.locks_waiting)

        desc = (
            f"Detected {len(cycles)} circular deadlock condition(s) across "
            f"{len(involved_pids)} processes: {sorted(list(involved_pids))}. "
            f"Cycles: {cycles}"
        )

        return AnomalyEvent(
            anomaly_type=AnomalyType.DEADLOCK,
            severity=SeverityLevel.CRITICAL,
            description=desc,
            involved_pids=sorted(list(involved_pids)),
            involved_resources=sorted(list(involved_resources)),
            cycle_paths=cycles,
            telemetry_snapshot={"cycles_count": len(cycles)}
        )

    def _check_cpu_anomalies(
        self,
        system_metrics: SystemMetrics,
        processes: List[ProcessTelemetry]
    ) -> List[AnomalyEvent]:
        events: List[AnomalyEvent] = []

        # System-wide CPU starvation
        if system_metrics.cpu_total_percent >= settings.CPU_CRITICAL_PERCENT:
            top_cpu_pids = [
                p.pid for p in sorted(processes, key=lambda x: x.cpu_percent, reverse=True)[:3]
                if p.cpu_percent > 20.0
            ]
            events.append(AnomalyEvent(
                anomaly_type=AnomalyType.CPU_STARVATION,
                severity=SeverityLevel.HIGH,
                description=(
                    f"System CPU starvation: {system_metrics.cpu_total_percent}% utilization. "
                    f"Top consuming processes: {top_cpu_pids}"
                ),
                involved_pids=top_cpu_pids,
                telemetry_snapshot={"cpu_total": system_metrics.cpu_total_percent}
            ))

        # Individual rogue process
        for p in processes:
            if p.cpu_percent >= settings.PROCESS_CPU_HOG_PERCENT and not p.is_system_daemon:
                events.append(AnomalyEvent(
                    anomaly_type=AnomalyType.ROGUE_PROCESS,
                    severity=SeverityLevel.HIGH,
                    description=(
                        f"Rogue CPU-consuming process detected: {p.name} (PID {p.pid}) "
                        f"using {p.cpu_percent}% CPU."
                    ),
                    involved_pids=[p.pid],
                    telemetry_snapshot={"cpu_percent": p.cpu_percent, "name": p.name}
                ))

        return events

    def _check_memory_anomalies(
        self,
        system_metrics: SystemMetrics,
        processes: List[ProcessTelemetry]
    ) -> Optional[AnomalyEvent]:
        ram_high = system_metrics.ram_percent >= settings.RAM_CRITICAL_PERCENT
        swap_thrashing = system_metrics.swap_percent >= settings.SWAP_CRITICAL_PERCENT

        if ram_high or swap_thrashing:
            severity = SeverityLevel.CRITICAL if (ram_high and swap_thrashing) else SeverityLevel.HIGH
            top_mem_procs = sorted(processes, key=lambda x: x.memory_rss_bytes, reverse=True)[:5]
            involved_pids = [p.pid for p in top_mem_procs if not p.is_system_daemon]

            return AnomalyEvent(
                anomaly_type=AnomalyType.OOM_THRASHING,
                severity=severity,
                description=(
                    f"Severe memory exhaustion / thrashing detected: RAM {system_metrics.ram_percent}%, "
                    f"Swap {system_metrics.swap_percent}%. Starvation imminent."
                ),
                involved_pids=involved_pids,
                telemetry_snapshot={
                    "ram_percent": system_metrics.ram_percent,
                    "swap_percent": system_metrics.swap_percent
                }
            )
        return None

    def _check_io_saturation(
        self,
        system_metrics: SystemMetrics,
        processes: List[ProcessTelemetry]
    ) -> Optional[AnomalyEvent]:
        if system_metrics.io_wait_percent >= settings.IO_WAIT_CRITICAL_PERCENT:
            # Sort by I/O read + write rate
            top_io = sorted(processes, key=lambda p: (p.io_read_bytes_sec + p.io_write_bytes_sec), reverse=True)[:3]
            involved_pids = [p.pid for p in top_io if not p.is_system_daemon]

            return AnomalyEvent(
                anomaly_type=AnomalyType.IO_SATURATION,
                severity=SeverityLevel.MEDIUM,
                description=(
                    f"Disk I/O saturation: IO wait {system_metrics.io_wait_percent}%. "
                    f"Read {system_metrics.io_read_bytes_sec / (1024*1024):.1f} MB/s, "
                    f"Write {system_metrics.io_write_bytes_sec / (1024*1024):.1f} MB/s."
                ),
                involved_pids=involved_pids,
                telemetry_snapshot={"io_wait": system_metrics.io_wait_percent}
            )
        return None

    def _check_priority_inversion(
        self,
        processes: List[ProcessTelemetry],
        proc_by_pid: Dict[int, ProcessTelemetry]
    ) -> Optional[AnomalyEvent]:
        """
        Detects if a low-priority process holds a resource that a high-priority process is blocked on.
        """
        for lock in self.lock_registry.get_all_locks():
            if lock.holder_pid and lock.waiting_pids:
                holder = proc_by_pid.get(lock.holder_pid)
                if not holder:
                    continue
                # In Linux, lower nice = higher priority (e.g. nice -10 vs nice +10)
                for waiter_pid in lock.waiting_pids:
                    waiter = proc_by_pid.get(waiter_pid)
                    if waiter and waiter.nice < holder.nice - 5:
                        return AnomalyEvent(
                            anomaly_type=AnomalyType.PRIORITY_INVERSION,
                            severity=SeverityLevel.MEDIUM,
                            description=(
                                f"Priority Inversion: Low-priority PID {holder.pid} (nice={holder.nice}) "
                                f"blocks high-priority PID {waiter.pid} (nice={waiter.nice}) on {lock.lock_id}"
                            ),
                            involved_pids=[holder.pid, waiter.pid],
                            involved_resources=[lock.lock_id]
                        )
        return None
