"""
Models for Process Recovery Score (PRS), action definitions, and remediation audit records.
"""

from enum import Enum
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
import time
import uuid


class RemediationActionType(str, Enum):
    THROTTLE_CFS = "THROTTLE_CFS"            # Clamp CPU quota via cgroups/nice
    RENICE_LOW = "RENICE_LOW"                # Deprioritize process (nice +10)
    SUSPEND_SIGSTOP = "SUSPEND_SIGSTOP"      # Pause process execution
    RESUME_SIGCONT = "RESUME_SIGCONT"        # Resume previously paused process
    GRACEFUL_SIGTERM = "GRACEFUL_SIGTERM"    # Polite termination with state flush grace
    FORCE_SIGKILL = "FORCE_SIGKILL"          # Hard termination fallback
    RELEASE_LOCK = "RELEASE_LOCK"            # Intervene on lock manager
    RESTART = "RESTART"                      # Restart service after remediation


class ScoreBreakdown(BaseModel):
    resource_yield: float = Field(..., description="Relief gained (CPU, RAM, IO, Locks)")
    collateral_damage: float = Field(..., description="Penalty for killing downstream dependents/IPC")
    restart_cost: float = Field(..., description="Penalty for uptime and accumulated compute loss")
    criticality: float = Field(..., description="System importance and priority weight")
    cycle_disruption: float = Field(default=0.0, description="Fraction of active deadlock cycles broken")
    raw_score: float = Field(..., description="Calculated composite score")


class ProcessRecoveryScore(BaseModel):
    pid: int
    process_name: str
    composite_prs: float = Field(..., description="Higher score = preferred remediation target")
    breakdown: ScoreBreakdown
    recommended_action: RemediationActionType
    is_protected: bool = False
    rationale: str


class RemediationAction(BaseModel):
    action_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    target_pid: int
    process_name: str
    action_type: RemediationActionType
    timestamp: float = Field(default_factory=time.time)
    success: bool = False
    dry_run: bool = False
    output_message: str = ""


class RemediationPlan(BaseModel):
    plan_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    anomaly_event_id: str
    anomaly_type: str
    timestamp: float = Field(default_factory=time.time)
    evaluated_scores: List[ProcessRecoveryScore] = Field(default_factory=list)
    selected_target: Optional[ProcessRecoveryScore] = None
    executed_actions: List[RemediationAction] = Field(default_factory=list)
    resolved: bool = False
    remediation_duration_ms: float = 0.0
    baseline_comparison: Dict[str, Any] = Field(
        default_factory=dict,
        description="Comparison vs standard OOM killer or naive first-seen deadlock breaker"
    )
