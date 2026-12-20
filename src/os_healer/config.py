"""
Configuration management for Self-Healing OS Resource Manager.
Defines thresholds, scoring weights, and execution safety settings.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field
from typing import Set, List


class HealerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HEALER_")

    # Operating Mode
    DRY_RUN: bool = Field(default=False, description="Simulate corrective actions without killing real processes")
    ENABLE_LIVE_HEALING: bool = Field(default=True, description="Enable automatic remediation when anomalies are detected")
    POLL_INTERVAL_SECONDS: float = Field(default=1.0, description="Telemetry collection polling period")

    # Anomaly Thresholds
    CPU_CRITICAL_PERCENT: float = Field(default=85.0, description="System-wide CPU threshold for starvation")
    PROCESS_CPU_HOG_PERCENT: float = Field(default=75.0, description="Single process CPU usage threshold")
    RAM_CRITICAL_PERCENT: float = Field(default=85.0, description="System RAM threshold for OOM threat")
    SWAP_CRITICAL_PERCENT: float = Field(default=60.0, description="System Swap threshold indicating thrashing")
    IO_WAIT_CRITICAL_PERCENT: float = Field(default=40.0, description="IO wait threshold indicating disk saturation")
    DEADLOCK_HOLD_TIMEOUT_SECONDS: float = Field(default=5.0, description="Seconds a lock wait must persist to be flagged")

    # Process Recovery Score (PRS) Weights
    WEIGHT_CPU_YIELD: float = 0.25
    WEIGHT_MEM_YIELD: float = 0.35
    WEIGHT_IO_YIELD: float = 0.15
    WEIGHT_LOCK_YIELD: float = 0.25

    WEIGHT_DEPENDENCY_DAMAGE: float = 1.5
    WEIGHT_RESTART_COST: float = 0.8
    WEIGHT_PRIORITY_CRITICALITY: float = 2.0
    WEIGHT_CYCLE_DISRUPTION: float = 2.5

    # Protected System PIDs and process names
    PROTECTED_PROCESS_NAMES: List[str] = [
        "systemd", "init", "kthreadd", "dbus-daemon", "sshd",
        "Xorg", "wayland", "gnome-shell", "hyprland", "sway",
        "os-healer", "python", "python3", "bash", "zsh", "sh"
    ]
    PROTECTED_PIDS: Set[int] = {0, 1, 2}

    # Web Dashboard and Telemetry Streaming
    HOST: str = "127.0.0.1"
    PORT: int = 8765
    MAX_HISTORY_ENTRIES: int = 200


settings = HealerSettings()
