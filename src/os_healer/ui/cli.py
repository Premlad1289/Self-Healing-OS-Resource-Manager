"""
Rich Terminal Live Dashboard for OS Healer.
Displays live OS telemetry, active deadlock cycles, PRS decisions, and healing actions.
"""

import time
import sys
from rich.console import Console
from rich.live import Live
from rich.layout import Layout
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from ..core.collector import TelemetryCollector, LockRegistry
from ..core.graph_engine import DependencyGraphEngine
from ..core.detector import AnomalyDetector
from ..core.healer import SelfHealingDispatcher
from ..config import settings


def create_header(sys_metrics) -> Panel:
    text = Text()
    text.append("Ω SELF-HEALING OS RESOURCE MANAGER ", style="bold cyan")
    text.append(" | ")
    text.append(f"CPU: {sys_metrics.cpu_total_percent}% ", style="bold yellow")
    text.append(f"RAM: {sys_metrics.ram_percent}% ", style="bold green")
    text.append(f"Swap: {sys_metrics.swap_percent}% ", style="bold magenta")
    text.append(f"I/O Wait: {sys_metrics.io_wait_percent}% ", style="bold blue")
    text.append(f"Procs: {sys_metrics.total_processes}", style="white")
    return Panel(text, style="blue")


def create_process_table(processes) -> Table:
    table = Table(title="Active Processes (Top Consumers & Lock Holders)", expand=True)
    table.add_column("PID", style="cyan", width=8)
    table.add_column("Name", style="white")
    table.add_column("CPU %", justify="right", style="yellow")
    table.add_column("RAM (MB)", justify="right", style="green")
    table.add_column("Locks Held", style="magenta")
    table.add_column("Locks Waiting", style="red")
    table.add_column("Daemon", justify="center")

    for p in processes[:10]:
        mem_mb = round(p.memory_rss_bytes / (1024 * 1024), 1)
        held_str = ", ".join(p.locks_held) if p.locks_held else "-"
        wait_str = ", ".join(p.locks_waiting) if p.locks_waiting else "-"
        daemon_str = "🛡️ Yes" if p.is_system_daemon else "No"

        table.add_row(
            str(p.pid),
            p.name[:20],
            f"{p.cpu_percent:.1f}%",
            f"{mem_mb}",
            held_str,
            wait_str,
            daemon_str
        )
    return table


def create_remediation_table(plan_history) -> Table:
    table = Table(title="Autonomous Remediation History (PRS Decisions)", expand=True)
    table.add_column("Time", style="cyan")
    table.add_column("Anomaly", style="red")
    table.add_column("Target PID", style="yellow")
    table.add_column("Process Name", style="white")
    table.add_column("PRS Score", justify="right", style="bold green")
    table.add_column("Action", style="magenta")
    table.add_column("Preserved Dependents", justify="right", style="green")

    for plan in reversed(plan_history[-6:]):
        t_str = time.strftime("%H:%M:%S", time.localtime(plan.timestamp))
        target = plan.selected_target
        pid_str = str(target.pid) if target else "N/A"
        name_str = target.process_name if target else "N/A"
        score_str = f"{target.composite_prs:.1f}" if target else "N/A"
        action_str = target.recommended_action.value if target else "N/A"
        
        comp = plan.baseline_comparison or {}
        saved_deps = comp.get("damage_reduction_dependents", 0)

        table.add_row(
            t_str,
            plan.anomaly_type,
            pid_str,
            name_str,
            score_str,
            action_str,
            f"+{saved_deps}"
        )
    return table


def run_cli_dashboard():
    console = Console()
    lock_reg = LockRegistry()
    collector = TelemetryCollector(lock_registry=lock_reg)
    graph_eng = DependencyGraphEngine()
    detector = AnomalyDetector(graph_eng, lock_reg)
    dispatcher = SelfHealingDispatcher(collector, graph_eng, lock_reg, dry_run=settings.DRY_RUN)

    layout = Layout()
    layout.split_column(
        Layout(name="header", size=3),
        Layout(name="body", ratio=1)
    )
    layout["body"].split_row(
        Layout(name="left", ratio=6),
        Layout(name="right", ratio=5)
    )

    with Live(layout, refresh_per_second=2, console=console, screen=True):
        while True:
            try:
                sys_metrics = collector.collect_system_metrics()
                procs = collector.collect_processes(limit=50)
                graph_eng.update_graph(procs, lock_reg.get_all_locks())

                anomalies = detector.detect_anomalies(sys_metrics, procs)
                if settings.ENABLE_LIVE_HEALING and anomalies:
                    for anomaly in anomalies:
                        dispatcher.execute_remediation(anomaly, procs, sys_metrics)

                layout["header"].update(create_header(sys_metrics))
                layout["left"].update(create_process_table(procs))
                layout["right"].update(create_remediation_table(dispatcher.plan_history))

                time.sleep(settings.POLL_INTERVAL_SECONDS)
            except KeyboardInterrupt:
                break
            except Exception as e:
                time.sleep(1)
