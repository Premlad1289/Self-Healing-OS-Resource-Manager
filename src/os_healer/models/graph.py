"""
Graph snapshot models for Dependency and Resource Allocation Graphs (RAG / WFG).
"""

from pydantic import BaseModel, Field
from typing import List, Dict, Any
import time


class GraphNode(BaseModel):
    id: str
    label: str
    node_type: str  # "PROCESS" or "RESOURCE_LOCK"
    pid: int = 0
    cpu_percent: float = 0.0
    memory_mb: float = 0.0
    is_deadlocked: bool = False
    in_degree: int = 0
    out_degree: int = 0


class GraphEdge(BaseModel):
    source: str
    target: str
    relation: str  # "HOLDS", "WAITS_FOR", "PARENT_OF", "IPC_WITH"
    weight: float = 1.0


class GraphSnapshot(BaseModel):
    timestamp: float = Field(default_factory=time.time)
    nodes: List[GraphNode] = Field(default_factory=list)
    edges: List[GraphEdge] = Field(default_factory=list)
    deadlock_cycles: List[List[str]] = Field(default_factory=list)
    total_processes: int = 0
    total_locks: int = 0
