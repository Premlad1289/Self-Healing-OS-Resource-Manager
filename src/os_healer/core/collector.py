"""
Continuous Telemetry Collector.
Captures system-wide metrics and per-process telemetry from Linux /proc and psutil,
and integrates with the Lock Registry for concurrency analysis.
"""

import os
import time
import psutil
from typing import Dict, List, Optional, Set, Tuple
from ..models.telemetry import SystemMetrics, ProcessTelemetry, LockResource
from ..config import settings


class LockRegistry:
    """
    In-memory registry for tracking locks (Mutexes, File Locks, Semaphores).
    Can ingest from Linux /proc/locks as well as synthetic chaos locks.
    """
    def __init__(self):
        self._locks: Dict[str, LockResource] = {}

    def register_lock(self, lock_id: str, resource_name: str, lock_type: str = "MUTEX") -> LockResource:
        if lock_id not in self._locks:
            self._locks[lock_id] = LockResource(
                lock_id=lock_id,
                resource_name=resource_name,
                lock_type=lock_type
            )
        return self._locks[lock_id]

    def acquire_lock(self, lock_id: str, pid: int) -> bool:
        lock = self._locks.get(lock_id)
        if not lock:
            lock = self.register_lock(lock_id, f"Resource_{lock_id}")
        
        if lock.holder_pid == pid:
            return True
        if lock.holder_pid is None:
            lock.holder_pid = pid
            lock.acquired_timestamp = time.time()
            if pid in lock.waiting_pids:
                lock.waiting_pids.remove(pid)
            return True
        else:
            if pid not in lock.waiting_pids:
                lock.waiting_pids.append(pid)
            return False

    def request_lock(self, lock_id: str, pid: int):
        lock = self._locks.get(lock_id)
        if not lock:
            lock = self.register_lock(lock_id, f"Resource_{lock_id}")
        if lock.holder_pid != pid and pid not in lock.waiting_pids:
            lock.waiting_pids.append(pid)

    def release_lock(self, lock_id: str, pid: int) -> bool:
        lock = self._locks.get(lock_id)
        if not lock or lock.holder_pid != pid:
            return False
        lock.holder_pid = None
        lock.acquired_timestamp = None
        # Hand off to next waiter if available
        if lock.waiting_pids:
            next_pid = lock.waiting_pids.pop(0)
            lock.holder_pid = next_pid
            lock.acquired_timestamp = time.time()
        return True

    def release_all_for_pid(self, pid: int) -> List[str]:
        released = []
        for lock_id, lock in list(self._locks.items()):
            if lock.holder_pid == pid:
                self.release_lock(lock_id, pid)
                released.append(lock_id)
            if pid in lock.waiting_pids:
                lock.waiting_pids.remove(pid)
        return released

    def get_all_locks(self) -> List[LockResource]:
        return list(self._locks.values())

    def get_locks_for_pid(self, pid: int) -> Tuple[List[str], List[str]]:
        held = [l.lock_id for l in self._locks.values() if l.holder_pid == pid]
        waiting = [l.lock_id for l in self._locks.values() if pid in l.waiting_pids]
        return held, waiting

    def clear(self):
        self._locks.clear()


class TelemetryCollector:
    """
    Collects system metrics and process telemetry across the operating system.
    Supports synthetic process augmentation for simulated deadlock / chaos testing.
    """
    def __init__(self, lock_registry: Optional[LockRegistry] = None):
        self.lock_registry = lock_registry or LockRegistry()
        self._last_io_counters = psutil.disk_io_counters()
        self._last_io_time = time.time()
        self._synthetic_processes: Dict[int, ProcessTelemetry] = {}
        # Prime psutil CPU percent calculations
        psutil.cpu_percent(interval=None)

    def register_synthetic_process(self, proc: ProcessTelemetry):
        self._synthetic_processes[proc.pid] = proc

    def remove_synthetic_process(self, pid: int):
        self._synthetic_processes.pop(pid, None)
        self.lock_registry.release_all_for_pid(pid)

    def clear_synthetic(self):
        self._synthetic_processes.clear()
        self.lock_registry.clear()

    def collect_system_metrics(self) -> SystemMetrics:
        cpu_percent = psutil.cpu_percent(interval=None)
        cpu_per_core = psutil.cpu_percent(interval=None, percpu=True)
        vmem = psutil.virtual_memory()
        swap = psutil.swap_memory()

        # Calculate I/O rates
        now = time.time()
        dt = max(0.001, now - self._last_io_time)
        io_read_rate = 0.0
        io_write_rate = 0.0
        try:
            curr_io = psutil.disk_io_counters()
            if curr_io and self._last_io_counters:
                io_read_rate = (curr_io.read_bytes - self._last_io_counters.read_bytes) / dt
                io_write_rate = (curr_io.write_bytes - self._last_io_counters.write_bytes) / dt
                self._last_io_counters = curr_io
        except Exception:
            pass
        self._last_io_time = now

        # CPU times for I/O wait (Linux specific)
        io_wait = 0.0
        try:
            cpu_times = psutil.cpu_times_percent(interval=None)
            io_wait = getattr(cpu_times, "iowait", 0.0)
        except Exception:
            pass

        # Adjust system metrics if synthetic processes consume resources
        synth_cpu_add = sum(p.cpu_percent for p in self._synthetic_processes.values())
        synth_mem_add = sum(p.memory_rss_bytes for p in self._synthetic_processes.values())
        
        effective_cpu = min(100.0, cpu_percent + synth_cpu_add)
        effective_ram_used = min(vmem.total, vmem.used + synth_mem_add)
        effective_ram_pct = (effective_ram_used / vmem.total) * 100.0 if vmem.total > 0 else 0.0

        return SystemMetrics(
            timestamp=now,
            cpu_total_percent=round(effective_cpu, 2),
            cpu_per_core_percent=cpu_per_core,
            ram_total_bytes=vmem.total,
            ram_used_bytes=effective_ram_used,
            ram_available_bytes=max(0, vmem.total - effective_ram_used),
            ram_percent=round(effective_ram_pct, 2),
            swap_total_bytes=swap.total,
            swap_used_bytes=swap.used,
            swap_percent=round(swap.percent, 2),
            io_read_bytes_sec=round(io_read_rate, 2),
            io_write_bytes_sec=round(io_write_rate, 2),
            io_wait_percent=round(io_wait, 2),
            total_processes=len(psutil.pids()) + len(self._synthetic_processes),
            active_threads=sum(p.num_threads for p in self._synthetic_processes.values())
        )

    def collect_processes(self, limit: int = 150) -> List[ProcessTelemetry]:
        """
        Collects live OS processes + registered synthetic processes.
        """
        results: List[ProcessTelemetry] = []
        now = time.time()

        # 1. Collect synthetic processes first
        for pid, synth in list(self._synthetic_processes.items()):
            held, waiting = self.lock_registry.get_locks_for_pid(pid)
            synth.locks_held = held
            synth.locks_waiting = waiting
            results.append(synth)

        # 2. Collect live OS processes
        # We sample high-resource or relevant processes to avoid overhead
        for proc in psutil.process_iter([
            'pid', 'ppid', 'name', 'status', 'cpu_percent',
            'memory_info', 'memory_percent', 'num_threads',
            'create_time', 'nice'
        ]):
            try:
                pinfo = proc.info
                pid = pinfo['pid']

                # Skip if already modeled synthetically
                if pid in self._synthetic_processes:
                    continue

                mem_info = pinfo.get('memory_info')
                rss = mem_info.rss if mem_info else 0
                vms = mem_info.vms if mem_info else 0
                
                create_time = pinfo.get('create_time') or now
                uptime = max(0.0, now - create_time)

                # Open FDs (Linux only, may require permission)
                num_fds = 0
                try:
                    num_fds = proc.num_fds()
                except (psutil.AccessDenied, psutil.NoSuchProcess, AttributeError):
                    pass

                # Sockets / connections
                open_sockets = 0
                try:
                    open_sockets = len(proc.net_connections(kind='inet'))
                except (psutil.AccessDenied, psutil.NoSuchProcess):
                    pass

                # CPU accumulated time
                cpu_time_acc = 0.0
                try:
                    times = proc.cpu_times()
                    cpu_time_acc = times.user + times.system
                except (psutil.AccessDenied, psutil.NoSuchProcess):
                    pass

                # Check children
                children = []
                try:
                    children = [c.pid for c in proc.children(recursive=False)]
                except (psutil.AccessDenied, psutil.NoSuchProcess):
                    pass

                name = pinfo.get('name') or f"proc_{pid}"
                is_daemon = (
                    pid in settings.PROTECTED_PIDS or
                    name in settings.PROTECTED_PROCESS_NAMES or
                    pinfo.get('ppid') == 1
                )

                held, waiting = self.lock_registry.get_locks_for_pid(pid)

                telemetry = ProcessTelemetry(
                    pid=pid,
                    ppid=pinfo.get('ppid') or 0,
                    name=name,
                    status=pinfo.get('status') or 'unknown',
                    cpu_percent=round(pinfo.get('cpu_percent') or 0.0, 2),
                    memory_rss_bytes=rss,
                    memory_vms_bytes=vms,
                    memory_percent=round(pinfo.get('memory_percent') or 0.0, 2),
                    num_threads=pinfo.get('num_threads') or 1,
                    num_fds=num_fds,
                    open_sockets=open_sockets,
                    uptime_seconds=round(uptime, 2),
                    cpu_time_accumulated=round(cpu_time_acc, 2),
                    nice=pinfo.get('nice') or 0,
                    is_system_daemon=is_daemon,
                    locks_held=held,
                    locks_waiting=waiting,
                    children_pids=children
                )
                results.append(telemetry)

            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

        # Sort by CPU + Memory descending to prioritize active processes
        results.sort(key=lambda p: (p.cpu_percent + p.memory_percent), reverse=True)
        return results[:limit]
