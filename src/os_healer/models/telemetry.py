"""
Telemetry models representing real-time OS state, system metrics, and per-process telemetry.
"""

from pydantic import BaseModel, Field
from typing import List, Optional, Set
import time


class LockResource(BaseModel):
    lock_id: str
    resource_name: str
    holder_pid: Optional[int] = None
    waiting_pids: List[int] = Field(default_factory=list)
    acquired_timestamp: Optional[float] = None
    lock_type: str = "MUTEX"  # MUTEX, RW_LOCK, FILE_LOCK, IPC_SEMAPHORE


class ProcessTelemetry(BaseModel):
    pid: int
    ppid: int = 0
    name: str
    status: str = "running"
    cpu_percent: float = 0.0
    memory_rss_bytes: int = 0
    memory_vms_bytes: int = 0
    memory_percent: float = 0.0
    num_threads: int = 1
    num_fds: int = 0
    open_sockets: int = 0
    io_read_bytes_sec: float = 0.0
    io_write_bytes_sec: float = 0.0
    uptime_seconds: float = 0.0
    cpu_time_accumulated: float = 0.0
    nice: int = 0
    priority: int = 20
    is_system_daemon: bool = False
    
    # Concurrency and Dependency Info
    locks_held: List[str] = Field(default_factory=list)
    locks_waiting: List[str] = Field(default_factory=list)
    children_pids: List[int] = Field(default_factory=list)
    ipc_peer_pids: List[int] = Field(default_factory=list)
    restart_cost_weight: float = 1.0


class SystemMetrics(BaseModel):
    timestamp: float = Field(default_factory=time.time)
    cpu_total_percent: float = 0.0
    cpu_per_core_percent: List[float] = Field(default_factory=list)
    ram_total_bytes: int = 0
    ram_used_bytes: int = 0
    ram_available_bytes: int = 0
    ram_percent: float = 0.0
    swap_total_bytes: int = 0
    swap_used_bytes: int = 0
    swap_percent: float = 0.0
    io_read_bytes_sec: float = 0.0
    io_write_bytes_sec: float = 0.0
    io_wait_percent: float = 0.0
    context_switches_sec: float = 0.0
    total_processes: int = 0
    active_threads: int = 0
