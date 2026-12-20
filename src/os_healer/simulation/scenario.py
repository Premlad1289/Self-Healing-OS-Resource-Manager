"""
Scenario Runner & Automated Benchmark Suite.
Executes end-to-end chaos tests and compares Self-Healing PRS against OS baselines.
"""

import time
from typing import Dict, Any, List
from .chaos import ChaosEngine
from ..core.collector import TelemetryCollector, LockRegistry
from ..core.graph_engine import DependencyGraphEngine
from ..core.detector import AnomalyDetector
from ..core.healer import SelfHealingDispatcher
from ..models.recovery import RemediationPlan


class ScenarioRunner:
    """
    Executes and benchmarks synthetic self-healing scenarios.
    """
    def __init__(self):
        self.lock_registry = LockRegistry()
        self.collector = TelemetryCollector(lock_registry=self.lock_registry)
        self.graph_engine = DependencyGraphEngine()
        self.detector = AnomalyDetector(self.graph_engine, self.lock_registry)
        self.dispatcher = SelfHealingDispatcher(
            collector=self.collector,
            graph_engine=self.graph_engine,
            lock_registry=self.lock_registry,
            dry_run=False
        )
        self.chaos = ChaosEngine(self.collector, self.lock_registry)

    def run_scenario(self, scenario_name: str) -> Dict[str, Any]:
        """
        Runs a named scenario and returns comprehensive telemetry and benchmark results.
        """
        start_time = time.time()
        meta = {}

        if scenario_name == "microservice_deadlock":
            meta = self.chaos.inject_microservice_deadlock()
        elif scenario_name == "dining_philosophers":
            meta = {"pids": self.chaos.inject_dining_philosophers(5)}
        elif scenario_name == "memory_leak_thrash":
            meta = {"leaker_pid": self.chaos.inject_memory_leak_thrash()}
        elif scenario_name == "rogue_cpu_spinner":
            meta = {"rogue_pid": self.chaos.inject_rogue_cpu_spinner()}
        elif scenario_name == "priority_inversion":
            meta = self.chaos.inject_priority_inversion()
        else:
            raise ValueError(f"Unknown scenario: {scenario_name}")

        # Step 1: Collect telemetry & update graph
        procs = self.collector.collect_processes()
        sys_metrics = self.collector.collect_system_metrics()
        self.graph_engine.update_graph(procs, self.lock_registry.get_all_locks())

        # Step 2: Detect anomalies
        anomalies = self.detector.detect_anomalies(sys_metrics, procs)

        # Step 3: Execute Self-Healing for each anomaly
        remediation_plans: List[RemediationPlan] = []
        for anomaly in anomalies:
            plan = self.dispatcher.execute_remediation(anomaly, procs, sys_metrics)
            remediation_plans.append(plan)

        # Step 4: Verify post-healing state
        post_procs = self.collector.collect_processes()
        post_sys = self.collector.collect_system_metrics()
        self.graph_engine.update_graph(post_procs, self.lock_registry.get_all_locks())
        post_cycles = self.graph_engine.detect_deadlock_cycles()

        total_duration = (time.time() - start_time) * 1000.0

        return {
            "scenario": scenario_name,
            "metadata": meta,
            "anomalies_detected": [a.model_dump() for a in anomalies],
            "remediation_plans": [p.model_dump() for p in remediation_plans],
            "post_healing": {
                "remaining_cycles": len(post_cycles),
                "resolved": len(post_cycles) == 0,
                "duration_ms": round(total_duration, 2)
            }
        }
