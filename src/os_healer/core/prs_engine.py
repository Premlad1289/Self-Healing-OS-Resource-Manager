"""
Process Recovery Score (PRS) Engine.
Novel multi-dimensional scoring algorithm that evaluates systemic yield vs collateral damage,
avoiding destructive naive terminations.
"""

import math
from typing import List, Dict, Tuple, Optional, Set
from ..models.telemetry import ProcessTelemetry, SystemMetrics
from ..models.anomaly import AnomalyEvent, AnomalyType, SeverityLevel
from ..models.recovery import (
    ProcessRecoveryScore,
    ScoreBreakdown,
    RemediationActionType
)
from .graph_engine import DependencyGraphEngine
from ..config import settings


ACTION_DISRUPTION_MULTIPLIERS = {
    RemediationActionType.THROTTLE_CFS: 0.1,
    RemediationActionType.RENICE_LOW: 0.15,
    RemediationActionType.SUSPEND_SIGSTOP: 0.35,
    RemediationActionType.RELEASE_LOCK: 0.5,
    RemediationActionType.GRACEFUL_SIGTERM: 0.85,
    RemediationActionType.FORCE_SIGKILL: 1.0,
}


class ProcessRecoveryScoreEngine:
    """
    Computes Process Recovery Scores and selects the optimal recovery target and action.
    """
    def __init__(self, graph_engine: DependencyGraphEngine):
        self.graph_engine = graph_engine

    def calculate_score(
        self,
        process: ProcessTelemetry,
        system_metrics: SystemMetrics,
        anomaly: AnomalyEvent,
        action: RemediationActionType = RemediationActionType.GRACEFUL_SIGTERM,
        total_locks_count: int = 1
    ) -> ProcessRecoveryScore:
        """
        Calculates the multi-dimensional PRS for a single process.
        """
        # 1. Protection check
        is_protected = (
            process.pid in settings.PROTECTED_PIDS or
            process.name.lower() in [n.lower() for n in settings.PROTECTED_PROCESS_NAMES] or
            process.is_system_daemon
        )

        if is_protected:
            return ProcessRecoveryScore(
                pid=process.pid,
                process_name=process.name,
                composite_prs=0.0,
                breakdown=ScoreBreakdown(
                    resource_yield=0.0,
                    collateral_damage=999.0,
                    restart_cost=999.0,
                    criticality=999.0,
                    cycle_disruption=0.0,
                    raw_score=0.0
                ),
                recommended_action=action,
                is_protected=True,
                rationale=f"Process '{process.name}' (PID {process.pid}) is a protected system entity."
            )

        # 2. Resource Yield Component Y(Pi)
        cpu_fraction = min(1.0, process.cpu_percent / 100.0)
        
        ram_total = max(1, system_metrics.ram_total_bytes)
        mem_fraction = min(1.0, process.memory_rss_bytes / ram_total)
        
        io_total_rate = process.io_read_bytes_sec + process.io_write_bytes_sec
        io_fraction = min(1.0, io_total_rate / (50.0 * 1024 * 1024))

        locks_held_count = len(process.locks_held)
        lock_fraction = locks_held_count / max(1, total_locks_count)

        w_cpu = settings.WEIGHT_CPU_YIELD
        w_mem = settings.WEIGHT_MEM_YIELD
        w_io = settings.WEIGHT_IO_YIELD
        w_lock = settings.WEIGHT_LOCK_YIELD

        if anomaly.anomaly_type in (AnomalyType.CPU_STARVATION, AnomalyType.ROGUE_PROCESS):
            w_cpu *= 2.0
        elif anomaly.anomaly_type == AnomalyType.OOM_THRASHING:
            w_mem *= 2.5
        elif anomaly.anomaly_type == AnomalyType.IO_SATURATION:
            w_io *= 2.0
        elif anomaly.anomaly_type == AnomalyType.DEADLOCK:
            w_lock *= 3.0

        resource_yield = (
            (w_cpu * cpu_fraction) +
            (w_mem * mem_fraction) +
            (w_io * io_fraction) +
            (w_lock * lock_fraction)
        )

        # 3. Collateral Damage & Dependency Impact D(Pi)
        cycle_pids = set()
        if anomaly.anomaly_type == AnomalyType.DEADLOCK and anomaly.cycle_paths:
            for c in anomaly.cycle_paths:
                cycle_pids.update(c)

        dep_count, dep_priority, _ = self.graph_engine.compute_collateral_impact(
            process.pid,
            exclude_cycle_pids=cycle_pids
        )
        collateral_damage = (
            (dep_count * settings.WEIGHT_DEPENDENCY_DAMAGE) +
            (process.open_sockets * 0.4) +
            (process.num_fds * 0.05) +
            (len(process.children_pids) * 1.2)
        )

        # 4. Restart & Computational Work Loss Cost R(Pi)
        log_uptime = math.log1p(max(0.0, process.uptime_seconds))
        cpu_time_ratio = process.cpu_time_accumulated / max(1.0, process.uptime_seconds)
        restart_cost = (
            (0.5 * log_uptime) +
            (1.0 * min(10.0, cpu_time_ratio * 10.0)) +
            (process.restart_cost_weight * 2.0)
        )

        # 5. Process Criticality K(Pi)
        niceness_penalty = max(0.0, (20 - process.nice) / 10.0)
        criticality = niceness_penalty * settings.WEIGHT_PRIORITY_CRITICALITY

        # 6. Cycle Disruption Efficiency C(Pi)
        cycle_disruption = 0.0
        if anomaly.anomaly_type == AnomalyType.DEADLOCK and anomaly.cycle_paths:
            total_cycles = len(anomaly.cycle_paths)
            cycles_with_proc = sum(1 for c in anomaly.cycle_paths if process.pid in c)
            cycle_disruption = cycles_with_proc / total_cycles

        # 7. Composite PRS Score Calculation
        disruption_multiplier = ACTION_DISRUPTION_MULTIPLIERS.get(action, 1.0)
        penalty_term = disruption_multiplier * (
            collateral_damage +
            (settings.WEIGHT_RESTART_COST * restart_cost) +
            criticality
        )

        cycle_multiplier = (1.0 + (settings.WEIGHT_CYCLE_DISRUPTION * cycle_disruption)) if anomaly.anomaly_type == AnomalyType.DEADLOCK else 1.0
        raw_score = (resource_yield * cycle_multiplier) / (1.0 + penalty_term)
        composite_prs = round(max(0.0, raw_score * 100.0), 3)

        rationale = (
            f"Yield={resource_yield:.2f}, Dependents={dep_count}, CycleBreaks={cycle_disruption:.2f}, "
            f"RestartCost={restart_cost:.2f}, Collateral={collateral_damage:.2f}"
        )

        return ProcessRecoveryScore(
            pid=process.pid,
            process_name=process.name,
            composite_prs=composite_prs,
            breakdown=ScoreBreakdown(
                resource_yield=round(resource_yield, 3),
                collateral_damage=round(collateral_damage, 3),
                restart_cost=round(restart_cost, 3),
                criticality=round(criticality, 3),
                cycle_disruption=round(cycle_disruption, 3),
                raw_score=round(raw_score, 4)
            ),
            recommended_action=action,
            is_protected=False,
            rationale=rationale
        )

    def select_optimal_recovery_plan(
        self,
        anomaly: AnomalyEvent,
        processes: List[ProcessTelemetry],
        system_metrics: SystemMetrics
    ) -> Tuple[ProcessRecoveryScore, List[ProcessRecoveryScore]]:
        proc_map = {p.pid: p for p in processes}
        candidate_pids: List[int] = []

        if anomaly.involved_pids:
            candidate_pids = anomaly.involved_pids
        else:
            candidate_pids = [p.pid for p in sorted(processes, key=lambda x: (x.cpu_percent + x.memory_percent), reverse=True)[:10]]

        default_action = self._determine_action_tier(anomaly)
        total_locks = sum(len(p.locks_held) for p in processes) or 1
        scored_candidates: List[ProcessRecoveryScore] = []

        for pid in candidate_pids:
            proc = proc_map.get(pid)
            if not proc:
                continue
            prs = self.calculate_score(
                process=proc,
                system_metrics=system_metrics,
                anomaly=anomaly,
                action=default_action,
                total_locks_count=total_locks
            )
            scored_candidates.append(prs)

        scored_candidates.sort(key=lambda s: s.composite_prs, reverse=True)

        if not scored_candidates:
            raise ValueError(f"No viable recovery candidates found for anomaly {anomaly.event_id}")

        top_candidate = scored_candidates[0]
        return top_candidate, scored_candidates

    def _determine_action_tier(self, anomaly: AnomalyEvent) -> RemediationActionType:
        if anomaly.anomaly_type == AnomalyType.ROGUE_PROCESS:
            return RemediationActionType.RENICE_LOW
        elif anomaly.anomaly_type == AnomalyType.CPU_STARVATION:
            return RemediationActionType.THROTTLE_CFS
        elif anomaly.anomaly_type == AnomalyType.PRIORITY_INVERSION:
            return RemediationActionType.SUSPEND_SIGSTOP
        elif anomaly.anomaly_type == AnomalyType.DEADLOCK:
            return RemediationActionType.GRACEFUL_SIGTERM
        elif anomaly.anomaly_type == AnomalyType.OOM_THRASHING:
            return RemediationActionType.GRACEFUL_SIGTERM
        return RemediationActionType.GRACEFUL_SIGTERM
