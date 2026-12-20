"""
Chaos & Workload Simulator for Self-Healing OS Resource Manager.
Provides realistic synthetic scenarios (Deadlocks, Memory Leaks, Rogue CPUs, Priority Inversion)
to validate self-healing behavior safely without destabilizing the host OS.
"""

import time
import psutil
from typing import List, Dict, Optional
from ..models.telemetry import ProcessTelemetry
from ..core.collector import TelemetryCollector, LockRegistry


class ChaosEngine:
    """
    Injects realistic failure scenarios into the telemetry collector and lock registry.
    """
    def __init__(self, collector: TelemetryCollector, lock_registry: LockRegistry):
        self.collector = collector
        self.lock_registry = lock_registry

    def inject_dining_philosophers(self, num_philosophers: int = 5) -> List[int]:
        """
        Classic Dining Philosophers deadlock:
        Philosopher i acquires Fork i and requests Fork (i+1)%N.
        All 5 get stuck in an unbroken cycle.
        """
        pids = []
        self.collector.clear_synthetic()

        base_pid = 7000
        for i in range(num_philosophers):
            pid = base_pid + i
            pids.append(pid)
            name = f"philosopher_{i}"
            uptime = 100.0 + (i * 50.0)
            mem = (50 + (i * 20)) * 1024 * 1024
            cpu = 5.0 + (i * 2.0)

            proc = ProcessTelemetry(
                pid=pid,
                name=name,
                cpu_percent=cpu,
                memory_rss_bytes=mem,
                uptime_seconds=uptime,
                cpu_time_accumulated=uptime * 0.1
            )
            self.collector.register_synthetic_process(proc)

        for i in range(num_philosophers):
            curr_pid = pids[i]
            fork_left = f"fork_{i}"
            fork_right = f"fork_{(i + 1) % num_philosophers}"

            self.lock_registry.acquire_lock(fork_left, curr_pid)
            self.lock_registry.request_lock(fork_right, curr_pid)

        return pids

    def inject_microservice_deadlock(self) -> Dict[str, int]:
        """
        Realistic Microservices scenario:
        - API Gateway (PID 8001): 8 downstream children, 30 open sockets, 2 hours uptime.
        - Payment Service (PID 8002): 2 children, 8 open sockets, 1 hour uptime.
        - Inventory Batch Worker (PID 8003): 0 children, 0 open sockets, 15 seconds uptime.
        A circular deadlock occurs between Payment Service and Inventory Batch Worker.
        PRS should smartly terminate or throttle the Inventory Batch Worker, preserving the Gateway.
        """
        self.collector.clear_synthetic()

        gateway = ProcessTelemetry(
            pid=8001,
            name="api_gateway",
            cpu_percent=18.0,
            memory_rss_bytes=600 * 1024 * 1024,
            uptime_seconds=7200.0,
            cpu_time_accumulated=450.0,
            children_pids=[8010, 8011, 8012],
            open_sockets=30,
            num_fds=80
        )
        payment = ProcessTelemetry(
            pid=8002,
            ppid=8001,
            name="payment_svc",
            cpu_percent=22.0,
            memory_rss_bytes=350 * 1024 * 1024,
            uptime_seconds=3600.0,
            cpu_time_accumulated=180.0,
            children_pids=[8020],
            open_sockets=8,
            num_fds=25
        )
        batch = ProcessTelemetry(
            pid=8003,
            name="inventory_batch_worker",
            cpu_percent=30.0,
            memory_rss_bytes=90 * 1024 * 1024,
            uptime_seconds=20.0,
            cpu_time_accumulated=5.0,
            children_pids=[],
            open_sockets=0,
            num_fds=4
        )

        for p in [gateway, payment, batch]:
            self.collector.register_synthetic_process(p)

        self.lock_registry.acquire_lock("order_lock", 8002)
        self.lock_registry.request_lock("inventory_lock", 8002)

        self.lock_registry.acquire_lock("inventory_lock", 8003)
        self.lock_registry.request_lock("order_lock", 8003)

        return {"gateway": 8001, "payment": 8002, "batch": 8003}

    def inject_memory_leak_thrash(self) -> int:
        """
        Injects a runaway memory leak process along with a long-running Redis cache.
        Scales dynamically with host RAM to ensure OOM condition is triggered.
        """
        self.collector.clear_synthetic()
        vmem = psutil.virtual_memory()
        total_ram = vmem.total

        # Redis cache holds 30% of total RAM, high uptime and many sockets
        redis = ProcessTelemetry(
            pid=8501,
            name="redis_cache_store",
            cpu_percent=5.0,
            memory_rss_bytes=int(total_ram * 0.30),
            uptime_seconds=86400.0,
            cpu_time_accumulated=3600.0,
            open_sockets=50,
            num_fds=100,
            restart_cost_weight=5.0
        )
        # Rogue leaky converter consumes 60% of total RAM, pushing total > 90%
        leaker = ProcessTelemetry(
            pid=8502,
            name="leaky_image_converter",
            cpu_percent=45.0,
            memory_rss_bytes=int(total_ram * 0.60),
            uptime_seconds=45.0,
            cpu_time_accumulated=20.0,
            open_sockets=1,
            num_fds=5,
            restart_cost_weight=0.2
        )

        self.collector.register_synthetic_process(redis)
        self.collector.register_synthetic_process(leaker)
        return 8502

    def inject_rogue_cpu_spinner(self) -> int:
        """
        Injects a rogue CPU spinning task.
        """
        self.collector.clear_synthetic()
        rogue = ProcessTelemetry(
            pid=8601,
            name="unthrottled_crypto_loop",
            cpu_percent=98.5,
            memory_rss_bytes=40 * 1024 * 1024,
            uptime_seconds=30.0,
            cpu_time_accumulated=28.0
        )
        self.collector.register_synthetic_process(rogue)
        return 8601

    def inject_priority_inversion(self) -> Dict[str, int]:
        """
        Injects a low-priority logging task holding a mutex needed by an audio processing thread.
        """
        self.collector.clear_synthetic()
        low = ProcessTelemetry(
            pid=8701,
            name="background_disk_sync",
            nice=18,
            cpu_percent=5.0,
            memory_rss_bytes=30 * 1024 * 1024
        )
        high = ProcessTelemetry(
            pid=8702,
            name="realtime_audio_dsp",
            nice=-15,
            cpu_percent=25.0,
            memory_rss_bytes=80 * 1024 * 1024
        )
        self.collector.register_synthetic_process(low)
        self.collector.register_synthetic_process(high)

        self.lock_registry.acquire_lock("dsp_bus_lock", 8701)
        self.lock_registry.request_lock("dsp_bus_lock", 8702)

        return {"low_task": 8701, "high_task": 8702}

    def clear(self):
        self.collector.clear_synthetic()
