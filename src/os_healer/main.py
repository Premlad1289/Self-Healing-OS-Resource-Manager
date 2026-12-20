"""
Unified CLI Entrypoint for Self-Healing OS Resource Manager.
Supports:
  os-healer web        - Run interactive Web Dashboard (FastAPI + WebSocket)
  os-healer cli        - Run Rich live Terminal UI
  os-healer benchmark  - Run automated comparative benchmark suite
"""

import sys
import uvicorn
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from .simulation.scenario import ScenarioRunner
from .config import settings


console = Console()


def run_benchmarks():
    console.print(Panel("[bold cyan]Running Self-Healing PRS vs OS Baselines Benchmark Suite[/bold cyan]"))
    runner = ScenarioRunner()
    scenarios = [
        ("microservice_deadlock", "Microservice Circular Lock Wait (Gateway vs Ephemeral Worker)"),
        ("dining_philosophers", "Classic 5-Philosopher Circular Mutex Deadlock"),
        ("memory_leak_thrash", "Runaway Leaker vs In-Memory Redis Cache"),
        ("rogue_cpu_spinner", "High-CPU Runaway Spinner"),
        ("priority_inversion", "Low-Priority Background Holder vs Real-Time DSP")
    ]

    table = Table(title="Benchmark Evaluation: PRS vs Standard OS Baselines", expand=True)
    table.add_column("Scenario", style="cyan")
    table.add_column("Anomaly Type", style="yellow")
    table.add_column("PRS Selected Target", style="bold white")
    table.add_column("Tiered Action", style="magenta")
    table.add_column("Collateral Preserved", justify="right", style="bold green")
    table.add_column("Compute Work Saved", justify="right", style="bold green")
    table.add_column("Resolution Latency", justify="right", style="blue")
    table.add_column("Verdict", style="green")

    for sc_name, sc_desc in scenarios:
        res = runner.run_scenario(sc_name)
        plans = res.get("remediation_plans", [])
        if plans:
            plan = plans[0]
            target = plan.get("selected_target", {})
            comp = plan.get("baseline_comparison", {})
            dur = res["post_healing"]["duration_ms"]

            saved_deps = comp.get("damage_reduction_dependents", 0)
            saved_work = comp.get("work_saved_cpu_seconds", 0.0)
            verdict = comp.get("superiority_verdict", "Resolved")

            table.add_row(
                sc_name,
                plan.get("anomaly_type", "N/A"),
                f"{target.get('process_name')} (PID {target.get('pid')})",
                str(target.get("recommended_action")),
                f"+{saved_deps} dependents",
                f"{saved_work:.1f}s CPU",
                f"{dur:.1f} ms",
                verdict
            )
        else:
            table.add_row(sc_name, "None", "None", "None", "0", "0", "0 ms", "No anomaly")

    console.print(table)


def main():
    args = sys.argv[1:]
    cmd = args[0] if args else "web"

    if cmd == "web":
        console.print(f"[bold green]Starting Web Dashboard on http://{settings.HOST}:{settings.PORT}[/bold green]")
        uvicorn.run("os_healer.ui.web_app:app", host=settings.HOST, port=settings.PORT, reload=False)
    elif cmd == "cli":
        from .ui.cli import run_cli_dashboard
        run_cli_dashboard()
    elif cmd == "benchmark":
        run_benchmarks()
    else:
        console.print(f"[red]Unknown command: {cmd}[/red]")
        console.print("Available commands: web, cli, benchmark")
        sys.exit(1)


if __name__ == "__main__":
    main()
