"""
Anomaly classification and event schemas.
"""

from enum import Enum
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
import time
import uuid


class AnomalyType(str, Enum):
    DEADLOCK = "DEADLOCK"
    CPU_STARVATION = "CPU_STARVATION"
    OOM_THRASHING = "OOM_THRASHING"
    IO_SATURATION = "IO_SATURATION"
    ROGUE_PROCESS = "ROGUE_PROCESS"
    PRIORITY_INVERSION = "PRIORITY_INVERSION"


class SeverityLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class AnomalyEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    timestamp: float = Field(default_factory=time.time)
    anomaly_type: AnomalyType
    severity: SeverityLevel
    description: str
    involved_pids: List[int] = Field(default_factory=list)
    involved_resources: List[str] = Field(default_factory=list)
    cycle_paths: List[List[int]] = Field(default_factory=list)
    telemetry_snapshot: Dict[str, Any] = Field(default_factory=dict)
    resolved: bool = False
    resolution_time: Optional[float] = None
