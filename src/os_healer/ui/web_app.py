"""
FastAPI Web Server and Real-time WebSocket Dashboard.
Provides interactive topology visualization, live telemetry charts,
chaos scenario injection, and remediation audit tracking.
"""

import asyncio
import json
import time
from typing import List, Dict, Any, Optional
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from ..core.collector import TelemetryCollector, LockRegistry
from ..core.graph_engine import DependencyGraphEngine
from ..core.detector import AnomalyDetector
from ..core.healer import SelfHealingDispatcher
from ..simulation.chaos import ChaosEngine
from ..simulation.scenario import ScenarioRunner
from ..config import settings


app = FastAPI(
    title="Self-Healing OS Resource Manager",
    description="Intelligent OS Resource Management with Process Recovery Score (PRS) Engine",
    version="0.1.0"
)

# Global engine instances
lock_registry = LockRegistry()
collector = TelemetryCollector(lock_registry=lock_registry)
graph_engine = DependencyGraphEngine()
detector = AnomalyDetector(graph_engine=graph_engine, lock_registry=lock_registry)
dispatcher = SelfHealingDispatcher(
    collector=collector,
    graph_engine=graph_engine,
    lock_registry=lock_registry,
    dry_run=settings.DRY_RUN
)
chaos = ChaosEngine(collector=collector, lock_registry=lock_registry)


class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        dead_conns = []
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                dead_conns.append(connection)
        for dead in dead_conns:
            self.disconnect(dead)


manager = ConnectionManager()
background_task: Optional[asyncio.Task] = None


async def monitoring_loop():
    while True:
        try:
            sys_metrics = collector.collect_system_metrics()
            processes = collector.collect_processes(limit=80)
            locks = lock_registry.get_all_locks()

            graph_engine.update_graph(processes, locks)
            cycles = graph_engine.detect_deadlock_cycles()

            anomalies = detector.detect_anomalies(sys_metrics, processes)

            if settings.ENABLE_LIVE_HEALING and anomalies:
                for anomaly in anomalies:
                    dispatcher.execute_remediation(anomaly, processes, sys_metrics)

            deadlocked_pids = set()
            for c in cycles:
                deadlocked_pids.update(c)

            snapshot = graph_engine.export_snapshot(
                deadlocked_pids=deadlocked_pids,
                focus_active_only=True
            )

            payload = {
                "timestamp": time.time(),
                "system": sys_metrics.model_dump(),
                "anomalies": [a.model_dump() for a in anomalies],
                "active_cycles": cycles,
                "recent_plans": [p.model_dump() for p in dispatcher.plan_history[-8:]],
                "graph": snapshot.model_dump(),
                "settings": {
                    "auto_heal": settings.ENABLE_LIVE_HEALING,
                    "dry_run": settings.DRY_RUN
                },
                "top_processes": [
                    {
                        "pid": p.pid,
                        "name": p.name,
                        "cpu": p.cpu_percent,
                        "mem_mb": round(p.memory_rss_bytes / (1024 * 1024), 1),
                        "threads": p.num_threads,
                        "locks_held": p.locks_held,
                        "locks_waiting": p.locks_waiting,
                        "nice": p.nice,
                        "is_daemon": p.is_system_daemon
                    }
                    for p in processes[:20]
                ]
            }
            await manager.broadcast(payload)

        except Exception:
            pass

        await asyncio.sleep(settings.POLL_INTERVAL_SECONDS)


@app.on_event("startup")
async def startup_event():
    global background_task
    background_task = asyncio.create_task(monitoring_loop())


@app.on_event("shutdown")
async def shutdown_event():
    global background_task
    if background_task:
        background_task.cancel()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            msg = json.loads(data)
            cmd = msg.get("action")
            if cmd == "HEAL_NOW":
                sys_metrics = collector.collect_system_metrics()
                processes = collector.collect_processes()
                anomalies = detector.detect_anomalies(sys_metrics, processes)
                for anomaly in anomalies:
                    dispatcher.execute_remediation(anomaly, processes, sys_metrics)
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)


@app.get("/api/status")
def get_status():
    sys_metrics = collector.collect_system_metrics()
    return {
        "status": "online",
        "auto_healing": settings.ENABLE_LIVE_HEALING,
        "dry_run": settings.DRY_RUN,
        "system": sys_metrics.model_dump(),
        "total_active_anomalies": len(detector.active_anomalies),
        "total_healed_plans": len(dispatcher.plan_history)
    }


class ChaosRequest(BaseModel):
    scenario: str


@app.post("/api/chaos/inject")
def inject_chaos(req: ChaosRequest):
    scenario = req.scenario
    if scenario == "dining_philosophers":
        pids = chaos.inject_dining_philosophers()
        return {"status": "success", "message": f"Injected Dining Philosophers with PIDs: {pids}"}
    elif scenario == "microservice_deadlock":
        meta = chaos.inject_microservice_deadlock()
        return {"status": "success", "message": "Injected Microservice Circular Deadlock", "meta": meta}
    elif scenario == "memory_leak_thrash":
        pid = chaos.inject_memory_leak_thrash()
        return {"status": "success", "message": f"Injected Leaky Image Converter (PID {pid})"}
    elif scenario == "rogue_cpu_spinner":
        pid = chaos.inject_rogue_cpu_spinner()
        return {"status": "success", "message": f"Injected Rogue CPU Task (PID {pid})"}
    elif scenario == "priority_inversion":
        meta = chaos.inject_priority_inversion()
        return {"status": "success", "message": "Injected Priority Inversion", "meta": meta}
    elif scenario == "clear":
        chaos.clear()
        detector.active_anomalies.clear()
        return {"status": "success", "message": "Cleared synthetic chaos"}
    else:
        raise HTTPException(status_code=400, detail=f"Unknown scenario: {scenario}")


@app.post("/api/settings/toggle-healing")
def toggle_healing():
    settings.ENABLE_LIVE_HEALING = not settings.ENABLE_LIVE_HEALING
    return {"enable_live_healing": settings.ENABLE_LIVE_HEALING}


@app.post("/api/settings/toggle-dry-run")
def toggle_dry_run():
    settings.DRY_RUN = not settings.DRY_RUN
    dispatcher.dry_run = settings.DRY_RUN
    return {"dry_run": settings.DRY_RUN}


@app.get("/", response_class=HTMLResponse)
def get_dashboard_html():
    return HTML_CONTENT


HTML_CONTENT = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>OS Self-Healing Resource Manager</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-page: #090d16;
            --bg-card: #111726;
            --bg-card-subtle: #172033;
            --border: #1e293b;
            --border-focus: #334155;
            
            --text-main: #f1f5f9;
            --text-muted: #94a3b8;
            --text-dim: #64748b;

            --accent-blue: #38bdf8;
            --accent-indigo: #6366f1;
            --accent-green: #22c55e;
            --accent-green-bg: rgba(34, 197, 94, 0.12);
            --accent-amber: #f59e0b;
            --accent-amber-bg: rgba(245, 158, 11, 0.12);
            --accent-red: #ef4444;
            --accent-red-bg: rgba(239, 68, 68, 0.12);
            
            --radius-sm: 6px;
            --radius-md: 10px;
            --radius-lg: 14px;
        }

        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }

        html {
            font-size: 16.5px;
        }

        body {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
            background-color: var(--bg-page);
            color: var(--text-main);
            min-height: 100vh;
            display: flex;
            flex-direction: column;
            line-height: 1.5;
            -webkit-font-smoothing: antialiased;
        }

        /* Top Navigation Bar */
        .topbar {
            background: rgba(17, 23, 38, 0.9);
            backdrop-filter: blur(12px);
            border-bottom: 1px solid var(--border);
            padding: 14px 28px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            position: sticky;
            top: 0;
            z-index: 50;
        }

        .brand-group {
            display: flex;
            align-items: center;
            gap: 14px;
        }

        .brand-icon {
            width: 36px;
            height: 36px;
            background: #1e293b;
            border: 1px solid #334155;
            border-radius: var(--radius-sm);
            display: flex;
            align-items: center;
            justify-content: center;
            color: var(--accent-blue);
            font-size: 1.05rem;
            font-weight: 700;
        }

        .brand-title {
            font-size: 1.15rem;
            font-weight: 600;
            letter-spacing: -0.01em;
            color: var(--text-main);
        }

        .brand-tag {
            font-size: 0.8rem;
            font-family: 'JetBrains Mono', monospace;
            background: var(--bg-card-subtle);
            border: 1px solid var(--border);
            color: var(--accent-blue);
            padding: 3px 10px;
            border-radius: 4px;
            margin-left: 8px;
        }

        .topbar-actions {
            display: flex;
            align-items: center;
            gap: 12px;
        }

        .status-pill {
            display: flex;
            align-items: center;
            gap: 8px;
            font-size: 0.82rem;
            font-family: 'JetBrains Mono', monospace;
            padding: 6px 14px;
            border-radius: 20px;
            background: var(--bg-card-subtle);
            border: 1px solid var(--border);
            color: var(--text-muted);
        }

        .status-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: var(--accent-green);
        }

        .btn {
            background: var(--bg-card-subtle);
            border: 1px solid var(--border);
            color: var(--text-main);
            padding: 8px 16px;
            border-radius: var(--radius-sm);
            font-size: 0.86rem;
            font-weight: 500;
            cursor: pointer;
            transition: all 0.15s ease;
            display: inline-flex;
            align-items: center;
            gap: 8px;
        }

        .btn:hover {
            background: #243049;
            border-color: var(--border-focus);
        }

        .btn-action {
            background: #2563eb;
            border-color: #3b82f6;
            color: #ffffff;
        }

        .btn-action:hover {
            background: #1d4ed8;
        }

        .btn-active {
            background: var(--accent-green-bg);
            border-color: rgba(34, 197, 94, 0.4);
            color: var(--accent-green);
        }

        /* Layout Container */
        .layout-container {
            max-width: 1680px;
            width: 100%;
            margin: 0 auto;
            padding: 22px 28px;
            display: flex;
            flex-direction: column;
            gap: 22px;
            flex: 1;
        }

        /* Metrics Grid */
        .metrics-grid {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 16px;
        }

        .metric-card {
            background: var(--bg-card);
            border: 1px solid var(--border);
            border-radius: var(--radius-md);
            padding: 16px 20px;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            height: 108px;
            position: relative;
            overflow: hidden;
        }

        .metric-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .metric-title {
            font-size: 0.8rem;
            font-weight: 600;
            color: var(--text-muted);
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }

        .metric-canvas-sparkline {
            position: absolute;
            right: 16px;
            bottom: 14px;
            width: 125px;
            height: 44px;
        }

        .metric-value-row {
            display: flex;
            align-items: baseline;
            gap: 8px;
        }

        .metric-val {
            font-size: 1.95rem;
            font-weight: 700;
            font-family: 'JetBrains Mono', monospace;
            color: var(--text-main);
        }

        .metric-sub {
            font-size: 0.84rem;
            color: var(--text-dim);
            font-family: 'JetBrains Mono', monospace;
        }

        /* Workload Bar */
        .workload-bar {
            background: var(--bg-card);
            border: 1px solid var(--border);
            border-radius: var(--radius-md);
            padding: 14px 20px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 16px;
        }

        .workload-label {
            font-size: 0.86rem;
            font-weight: 600;
            color: var(--text-muted);
            white-space: nowrap;
        }

        .workload-buttons {
            display: flex;
            align-items: center;
            gap: 10px;
            flex-wrap: wrap;
        }

        .workload-btn {
            background: var(--bg-card-subtle);
            border: 1px solid var(--border);
            color: var(--text-main);
            padding: 7px 14px;
            border-radius: var(--radius-sm);
            font-size: 0.84rem;
            font-weight: 500;
            cursor: pointer;
            transition: all 0.15s ease;
        }

        .workload-btn:hover {
            border-color: var(--accent-blue);
            color: #ffffff;
            background: #1e2c45;
        }

        .workload-btn-danger {
            border-color: rgba(239, 68, 68, 0.4);
            color: #f87171;
        }

        .workload-btn-danger:hover {
            background: var(--accent-red-bg);
            border-color: var(--accent-red);
        }

        /* Two-Column Main Layout */
        .workspace-split {
            display: grid;
            grid-template-columns: 1.35fr 1fr;
            gap: 20px;
            align-items: start;
        }

        .col-stack {
            display: flex;
            flex-direction: column;
            gap: 20px;
        }

        .panel {
            background: var(--bg-card);
            border: 1px solid var(--border);
            border-radius: var(--radius-md);
            padding: 18px 22px;
            display: flex;
            flex-direction: column;
            gap: 16px;
        }

        .panel-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 1px solid var(--border);
            padding-bottom: 12px;
        }

        .panel-title {
            font-size: 1.02rem;
            font-weight: 600;
            color: var(--text-main);
            display: flex;
            align-items: center;
            gap: 8px;
        }

        .panel-legend {
            display: flex;
            align-items: center;
            gap: 14px;
            font-size: 0.8rem;
            color: var(--text-muted);
            font-family: 'JetBrains Mono', monospace;
        }

        .legend-item {
            display: flex;
            align-items: center;
            gap: 5px;
        }

        .legend-dot {
            width: 9px;
            height: 9px;
            border-radius: 50%;
        }

        /* Topology Canvas */
        .canvas-container {
            position: relative;
            width: 100%;
            height: 400px;
            background: #0b101c;
            border-radius: var(--radius-sm);
            border: 1px solid var(--border);
            overflow: hidden;
        }

        #graphCanvas {
            width: 100%;
            height: 100%;
            display: block;
        }

        .canvas-empty-hint {
            position: absolute;
            top: 50%;
            left: 50%;
            transform: translate(-50%, -50%);
            color: var(--text-dim);
            font-size: 0.84rem;
            pointer-events: none;
            text-align: center;
        }

        /* Process Table */
        .table-wrap {
            max-height: 320px;
            overflow-y: auto;
            border: 1px solid var(--border);
            border-radius: var(--radius-sm);
        }

        table {
            width: 100%;
            border-collapse: collapse;
            font-size: 0.82rem;
            font-family: 'JetBrains Mono', monospace;
            text-align: left;
        }

        th {
            background: var(--bg-card-subtle);
            padding: 10px 14px;
            font-weight: 600;
            color: var(--text-muted);
            border-bottom: 1px solid var(--border);
            position: sticky;
            top: 0;
            z-index: 2;
        }

        td {
            padding: 8px 14px;
            border-bottom: 1px solid #182236;
            color: var(--text-main);
        }

        tr:hover td {
            background: rgba(255, 255, 255, 0.02);
        }

        /* Anomaly Cards */
        .anomaly-feed {
            display: flex;
            flex-direction: column;
            gap: 10px;
            max-height: 290px;
            overflow-y: auto;
        }

        .anomaly-row {
            background: var(--bg-card-subtle);
            border-left: 4px solid var(--accent-red);
            border: 1px solid var(--border);
            border-left-width: 4px;
            border-radius: var(--radius-sm);
            padding: 12px 16px;
            display: flex;
            flex-direction: column;
            gap: 6px;
        }

        .anomaly-row-header {
            display: flex;
            justify-content: space-between;
            font-size: 0.84rem;
            font-weight: 600;
        }

        .anomaly-type {
            color: #f87171;
            font-family: 'JetBrains Mono', monospace;
        }

        .anomaly-desc {
            font-size: 0.82rem;
            color: var(--text-muted);
        }

        /* PRS Audit Trail Cards */
        .audit-feed {
            display: flex;
            flex-direction: column;
            gap: 12px;
            max-height: 440px;
            overflow-y: auto;
        }

        .audit-card {
            background: var(--bg-card-subtle);
            border: 1px solid var(--border);
            border-radius: var(--radius-sm);
            padding: 14px 16px;
            display: flex;
            flex-direction: column;
            gap: 9px;
            font-size: 0.84rem;
        }

        .audit-card-top {
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .audit-title {
            font-weight: 600;
            color: var(--text-main);
            display: flex;
            align-items: center;
            gap: 8px;
            font-size: 0.92rem;
        }

        .badge-prs-score {
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.76rem;
            font-weight: 600;
            padding: 2px 7px;
            border-radius: 4px;
            background: rgba(56, 189, 248, 0.12);
            color: var(--accent-blue);
            border: 1px solid rgba(56, 189, 248, 0.25);
        }

        .badge-action {
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.74rem;
            font-weight: 600;
            padding: 3px 8px;
            border-radius: 4px;
            background: var(--accent-green-bg);
            color: var(--accent-green);
        }

        .audit-grid {
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 8px;
            background: #0c1220;
            border: 1px solid #1a253a;
            border-radius: 4px;
            padding: 10px 12px;
            font-size: 0.8rem;
            font-family: 'JetBrains Mono', monospace;
        }

        .audit-grid-label {
            color: var(--text-dim);
        }

        .audit-grid-val {
            color: var(--text-main);
            font-weight: 600;
        }

        .audit-comparison {
            font-size: 0.82rem;
            color: var(--accent-green);
            background: rgba(34, 197, 94, 0.06);
            border: 1px solid rgba(34, 197, 94, 0.15);
            padding: 7px 10px;
            border-radius: 4px;
        }

        .empty-placeholder {
            text-align: center;
            padding: 35px 10px;
            color: var(--text-dim);
            font-size: 0.84rem;
        }
    </style>
</head>
<body>
    <!-- Topbar -->
    <header class="topbar">
        <div class="brand-group">
            <div class="brand-icon">Ω</div>
            <div class="brand-title">OS Self-Healing Manager</div>
            <span class="brand-tag">PRS Optimization Core</span>
        </div>

        <div class="topbar-actions">
            <div class="status-pill">
                <div class="status-dot" id="statusDot"></div>
                <span id="connLabel">Connected</span>
            </div>
            <button class="btn" id="dryRunToggle" onclick="toggleDryRun()">Mode: Live Signals</button>
            <button class="btn btn-active" id="autoHealToggle" onclick="toggleAutoHeal()">Auto-Heal: Enabled</button>
            <button class="btn btn-action" onclick="triggerManualHeal()">Evaluate & Heal</button>
        </div>
    </header>

    <main class="layout-container">
        <!-- 4 Top Metric Cards -->
        <section class="metrics-grid">
            <div class="metric-card">
                <div class="metric-header">
                    <span class="metric-title">CPU Utilization</span>
                </div>
                <div class="metric-value-row">
                    <span class="metric-val" id="cpuVal">0.0%</span>
                    <span class="metric-sub" id="cpuCores">12 cores</span>
                </div>
                <canvas class="metric-canvas-sparkline" id="cpuSpark"></canvas>
            </div>

            <div class="metric-card">
                <div class="metric-header">
                    <span class="metric-title">Memory (RAM)</span>
                </div>
                <div class="metric-value-row">
                    <span class="metric-val" id="ramVal">0.0%</span>
                    <span class="metric-sub" id="ramGb">0 / 0 GB</span>
                </div>
                <canvas class="metric-canvas-sparkline" id="ramSpark"></canvas>
            </div>

            <div class="metric-card">
                <div class="metric-header">
                    <span class="metric-title">Disk I/O Rate</span>
                </div>
                <div class="metric-value-row">
                    <span class="metric-val" id="ioVal">0.0</span>
                    <span class="metric-sub">MB/s</span>
                </div>
                <canvas class="metric-canvas-sparkline" id="ioSpark"></canvas>
            </div>

            <div class="metric-card">
                <div class="metric-header">
                    <span class="metric-title">Deadlock Cycles</span>
                </div>
                <div class="metric-value-row">
                    <span class="metric-val" id="cycleCountVal" style="color: var(--accent-green);">0</span>
                    <span class="metric-sub" id="cycleStatus">Clean</span>
                </div>
                <canvas class="metric-canvas-sparkline" id="cycleSpark"></canvas>
            </div>
        </section>

        <!-- Workload / Chaos Bar -->
        <section class="workload-bar">
            <span class="workload-label">Chaos & Workload Testing:</span>
            <div class="workload-buttons">
                <button class="workload-btn" onclick="injectChaos('microservice_deadlock')">Microservice Deadlock</button>
                <button class="workload-btn" onclick="injectChaos('dining_philosophers')">Dining Philosophers</button>
                <button class="workload-btn" onclick="injectChaos('memory_leak_thrash')">Memory Leak Storm</button>
                <button class="workload-btn" onclick="injectChaos('rogue_cpu_spinner')">CPU Runaway Task</button>
                <button class="workload-btn" onclick="injectChaos('priority_inversion')">Priority Inversion</button>
                <button class="workload-btn workload-btn-danger" onclick="injectChaos('clear')">Clear Simulation</button>
            </div>
        </section>

        <!-- Main Workspace Split: 60% Left / 40% Right -->
        <div class="workspace-split">
            <!-- Left Column: Graph Topology & Process Table -->
            <div class="col-stack">
                <!-- Graph Topology -->
                <div class="panel">
                    <div class="panel-header">
                        <div class="panel-title">
                            <span>Dependency & Resource Allocation Graph</span>
                        </div>
                        <div class="panel-legend">
                            <div class="legend-item"><span class="legend-dot" style="background: #38bdf8;"></span> Process</div>
                            <div class="legend-item"><span class="legend-dot" style="background: #f59e0b;"></span> Mutex / Lock</div>
                            <div class="legend-item"><span class="legend-dot" style="background: #ef4444;"></span> Deadlocked</div>
                        </div>
                    </div>

                    <div class="canvas-container">
                        <canvas id="graphCanvas"></canvas>
                        <div class="canvas-empty-hint" id="graphEmptyHint">No lock contention. Displaying active processes.</div>
                    </div>
                </div>

                <!-- Process Table -->
                <div class="panel">
                    <div class="panel-header">
                        <div class="panel-title">Active Process Monitor</div>
                        <input type="text" id="procSearch" placeholder="Filter processes..." 
                               style="background: var(--bg-card-subtle); border: 1px solid var(--border); color: var(--text-main); padding: 6px 12px; border-radius: 4px; font-size: 0.82rem; font-family: monospace;"
                               oninput="filterProcesses()">
                    </div>
                    <div class="table-wrap">
                        <table>
                            <thead>
                                <tr>
                                    <th>PID</th>
                                    <th>Process Name</th>
                                    <th>CPU %</th>
                                    <th>RAM (MB)</th>
                                    <th>Locks Held</th>
                                    <th>Waiting On</th>
                                    <th>Nice</th>
                                </tr>
                            </thead>
                            <tbody id="procTableBody">
                                <tr><td colspan="7" class="empty-placeholder">Sampling processes...</td></tr>
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>

            <!-- Right Column: Anomaly Feed & Remediation Audit -->
            <div class="col-stack">
                <!-- Anomaly Feed -->
                <div class="panel">
                    <div class="panel-header">
                        <div class="panel-title">Live Anomaly Feed</div>
                        <span id="anomalyBadge" style="font-size: 0.8rem; color: var(--text-muted); font-family: monospace;">0 Active</span>
                    </div>
                    <div class="anomaly-feed" id="anomalyFeed">
                        <div class="empty-placeholder">No active resource pressure or deadlock detected.</div>
                    </div>
                </div>

                <!-- PRS Remediation Audit -->
                <div class="panel">
                    <div class="panel-header">
                        <div class="panel-title">Remediation Audit (PRS vs OS Baseline)</div>
                        <span style="font-size: 0.8rem; color: var(--accent-blue); font-family: monospace;">Multi-Parametric Decisions</span>
                    </div>
                    <div class="audit-feed" id="auditFeed">
                        <div class="empty-placeholder">Awaiting anomaly triggers and self-healing decisions.</div>
                    </div>
                </div>
            </div>
        </div>
    </main>

    <script>
        // Real-time sparkline histories (last 30 samples)
        const HISTORY_LEN = 30;
        const cpuHistory = new Array(HISTORY_LEN).fill(0);
        const ramHistory = new Array(HISTORY_LEN).fill(0);
        const ioHistory = new Array(HISTORY_LEN).fill(0);
        const cycleHistory = new Array(HISTORY_LEN).fill(0);

        let latestTopProcesses = [];
        let ws;
        let graphData = { nodes: [], edges: [] };

        const graphCanvas = document.getElementById('graphCanvas');
        const gCtx = graphCanvas.getContext('2d');

        function resizeCanvas() {
            const rect = graphCanvas.parentElement.getBoundingClientRect();
            const dpr = window.devicePixelRatio || 1;
            graphCanvas.width = rect.width * dpr;
            graphCanvas.height = rect.height * dpr;
            gCtx.scale(dpr, dpr);
            drawGraph();
        }
        window.addEventListener('resize', resizeCanvas);
        setTimeout(resizeCanvas, 50);

        // Draw sparkline curve
        function drawSparkline(canvasId, history, strokeColor, fillColor) {
            const c = document.getElementById(canvasId);
            if (!c) return;
            const ctx = c.getContext('2d');
            const dpr = window.devicePixelRatio || 1;
            const w = c.clientWidth;
            const h = c.clientHeight;

            if (c.width !== w * dpr || c.height !== h * dpr) {
                c.width = w * dpr;
                c.height = h * dpr;
                ctx.scale(dpr, dpr);
            }

            ctx.clearRect(0, 0, w, h);
            if (history.length < 2) return;

            const maxVal = Math.max(...history, 1.0);
            const step = w / (history.length - 1);

            ctx.beginPath();
            ctx.moveTo(0, h - (history[0] / maxVal) * (h - 8) - 4);

            for (let i = 1; i < history.length; i++) {
                const x = i * step;
                const y = h - (history[i] / maxVal) * (h - 8) - 4;
                ctx.lineTo(x, y);
            }

            ctx.strokeStyle = strokeColor;
            ctx.lineWidth = 2.0;
            ctx.stroke();

            // Fill under curve
            ctx.lineTo(w, h);
            ctx.lineTo(0, h);
            ctx.closePath();
            ctx.fillStyle = fillColor;
            ctx.fill();
        }

        function connectWebSocket() {
            const loc = window.location;
            const wsProtocol = loc.protocol === 'https:' ? 'wss:' : 'ws:';
            const wsUrl = `${wsProtocol}//${loc.host}/ws`;

            ws = new WebSocket(wsUrl);

            ws.onopen = () => {
                document.getElementById('statusDot').style.background = 'var(--accent-green)';
                document.getElementById('connLabel').innerText = 'Telemetry Live';
            };

            ws.onmessage = (event) => {
                const data = JSON.parse(event.data);
                updateDashboard(data);
            };

            ws.onclose = () => {
                document.getElementById('statusDot').style.background = 'var(--accent-red)';
                document.getElementById('connLabel').innerText = 'Disconnected';
                setTimeout(connectWebSocket, 2000);
            };
        }

        function updateDashboard(data) {
            const sys = data.system;
            const cpu = sys.cpu_total_percent;
            const ram = sys.ram_percent;
            const io = (sys.io_read_bytes_sec + sys.io_write_bytes_sec) / (1024 * 1024);
            const cycles = data.active_cycles ? data.active_cycles.length : 0;

            // Push history
            cpuHistory.push(cpu); cpuHistory.shift();
            ramHistory.push(ram); ramHistory.shift();
            ioHistory.push(io); ioHistory.shift();
            cycleHistory.push(cycles); cycleHistory.shift();

            // Render Metrics
            document.getElementById('cpuVal').innerText = `${cpu.toFixed(1)}%`;
            if (sys.cpu_per_core_percent) {
                document.getElementById('cpuCores').innerText = `${sys.cpu_per_core_percent.length} cores active`;
            }

            document.getElementById('ramVal').innerText = `${ram.toFixed(1)}%`;
            const usedGb = (sys.ram_used_bytes / (1024**3)).toFixed(1);
            const totalGb = (sys.ram_total_bytes / (1024**3)).toFixed(1);
            document.getElementById('ramGb').innerText = `${usedGb} / ${totalGb} GB`;

            document.getElementById('ioVal').innerText = io.toFixed(1);

            const cycleEl = document.getElementById('cycleCountVal');
            cycleEl.innerText = cycles;
            if (cycles > 0) {
                cycleEl.style.color = 'var(--accent-red)';
                document.getElementById('cycleStatus').innerText = 'DEADLOCK ACTIVE';
                document.getElementById('cycleStatus').style.color = 'var(--accent-red)';
            } else {
                cycleEl.style.color = 'var(--accent-green)';
                document.getElementById('cycleStatus').innerText = 'Clean';
                document.getElementById('cycleStatus').style.color = 'var(--text-dim)';
            }

            // Sparklines
            drawSparkline('cpuSpark', cpuHistory, '#38bdf8', 'rgba(56, 189, 248, 0.12)');
            drawSparkline('ramSpark', ramHistory, '#818cf8', 'rgba(129, 140, 248, 0.12)');
            drawSparkline('ioSpark', ioHistory, '#f59e0b', 'rgba(245, 158, 11, 0.12)');
            drawSparkline('cycleSpark', cycleHistory, cycles > 0 ? '#ef4444' : '#22c55e', cycles > 0 ? 'rgba(239, 68, 68, 0.12)' : 'rgba(34, 197, 94, 0.05)');

            // Settings buttons
            if (data.settings) {
                const healBtn = document.getElementById('autoHealToggle');
                healBtn.innerText = `Auto-Heal: ${data.settings.auto_heal ? 'Enabled' : 'Disabled'}`;
                healBtn.className = data.settings.auto_heal ? 'btn btn-active' : 'btn';

                const dryBtn = document.getElementById('dryRunToggle');
                dryBtn.innerText = `Mode: ${data.settings.dry_run ? 'Dry-Run (Sim)' : 'Live Signals'}`;
            }

            // Top Processes
            latestTopProcesses = data.top_processes || [];
            filterProcesses();

            // Anomalies
            const anomBadge = document.getElementById('anomalyBadge');
            const anomFeed = document.getElementById('anomalyFeed');
            const anomCount = data.anomalies ? data.anomalies.length : 0;
            anomBadge.innerText = `${anomCount} Active`;

            if (anomCount === 0) {
                anomFeed.innerHTML = '<div class="empty-placeholder">No active resource pressure or deadlock detected.</div>';
            } else {
                anomFeed.innerHTML = data.anomalies.map(a => `
                    <div class="anomaly-row">
                        <div class="anomaly-row-header">
                            <span class="anomaly-type">${a.anomaly_type}</span>
                            <span style="color: ${a.severity === 'CRITICAL' ? 'var(--accent-red)' : 'var(--accent-amber)'}; font-family: monospace;">${a.severity}</span>
                        </div>
                        <div class="anomaly-desc">${a.description}</div>
                    </div>
                `).join('');
            }

            // Remediation Plans
            const auditFeed = document.getElementById('auditFeed');
            const plans = data.recent_plans || [];
            if (plans.length === 0) {
                auditFeed.innerHTML = '<div class="empty-placeholder">Awaiting anomaly triggers and self-healing decisions.</div>';
            } else {
                auditFeed.innerHTML = plans.map(p => {
                    const target = p.selected_target || {};
                    const b = target.breakdown || {};
                    const comp = p.baseline_comparison || {};
                    const savedDeps = comp.damage_reduction_dependents || 0;
                    const savedCpu = comp.work_saved_cpu_seconds || 0;
                    const timeStr = new Date(p.timestamp * 1000).toLocaleTimeString();

                    return `
                        <div class="audit-card">
                            <div class="audit-card-top">
                                <div class="audit-title">
                                    <span>${p.anomaly_type}</span>
                                    <span class="badge-prs-score">PRS: ${target.composite_prs ? target.composite_prs.toFixed(1) : 0}</span>
                                </div>
                                <span class="badge-action">${target.recommended_action || 'RESOLVED'}</span>
                            </div>

                            <div style="color: var(--text-muted); font-size: 0.8rem;">
                                Target: <strong>${target.process_name || 'N/A'}</strong> (PID ${target.pid || 'N/A'}) &middot; ${timeStr}
                            </div>

                            <div class="audit-grid">
                                <div><span class="audit-grid-label">Yield:</span> <span class="audit-grid-val">${b.resource_yield || 0}</span></div>
                                <div><span class="audit-grid-label">Damage:</span> <span class="audit-grid-val">${b.collateral_damage || 0}</span></div>
                                <div><span class="audit-grid-label">Restart:</span> <span class="audit-grid-val">${b.restart_cost || 0}</span></div>
                            </div>

                            <div class="audit-comparison">
                                <strong>Superiority vs Baseline:</strong> Preserved ${savedDeps} dependents &middot; Saved ${savedCpu}s compute
                            </div>
                        </div>
                    `;
                }).reverse().join('');
            }

            // Graph
            if (data.graph) {
                graphData = data.graph;
                drawGraph();
            }
        }

        // Draw clean Topology Graph with scaled typography
        function drawGraph() {
            const rect = graphCanvas.getBoundingClientRect();
            const w = rect.width;
            const h = rect.height;

            gCtx.clearRect(0, 0, w, h);
            const hint = document.getElementById('graphEmptyHint');

            if (!graphData.nodes || graphData.nodes.length === 0) {
                if (hint) hint.style.display = 'block';
                return;
            }
            if (hint) hint.style.display = 'none';

            const nodePositions = {};
            const nodes = graphData.nodes;
            const count = nodes.length;
            const centerX = w / 2;
            const centerY = h / 2;
            const radius = Math.min(centerX, centerY) - 50;

            // Arrange nodes neatly around center
            nodes.forEach((node, idx) => {
                const angle = (idx / count) * 2 * Math.PI - Math.PI / 2;
                nodePositions[node.id] = {
                    x: centerX + radius * Math.cos(angle),
                    y: centerY + radius * Math.sin(angle),
                    node: node
                };
            });

            // Draw clean directed edges
            if (graphData.edges) {
                graphData.edges.forEach(e => {
                    const src = nodePositions[e.source];
                    const dst = nodePositions[e.target];
                    if (src && dst) {
                        gCtx.beginPath();
                        gCtx.moveTo(src.x, src.y);
                        gCtx.lineTo(dst.x, dst.y);

                        const isWait = e.relation === 'WAITS_FOR';
                        gCtx.strokeStyle = isWait ? '#ef4444' : '#334155';
                        gCtx.lineWidth = isWait ? 2.25 : 1.5;
                        gCtx.stroke();

                        // Clean arrow
                        const angle = Math.atan2(dst.y - src.y, dst.x - src.x);
                        const arrowSize = 7;
                        const offset = 22;
                        const ax = dst.x - offset * Math.cos(angle);
                        const ay = dst.y - offset * Math.sin(angle);

                        gCtx.beginPath();
                        gCtx.moveTo(ax, ay);
                        gCtx.lineTo(ax - arrowSize * Math.cos(angle - Math.PI / 6), ay - arrowSize * Math.sin(angle - Math.PI / 6));
                        gCtx.lineTo(ax - arrowSize * Math.cos(angle + Math.PI / 6), ay - arrowSize * Math.sin(angle + Math.PI / 6));
                        gCtx.fillStyle = isWait ? '#ef4444' : '#475569';
                        gCtx.fill();
                    }
                });
            }

            // Draw nodes with generous radius
            Object.values(nodePositions).forEach(p => {
                const n = p.node;
                const isLock = n.node_type === 'RESOURCE_LOCK';
                const isDeadlocked = n.is_deadlocked;

                gCtx.beginPath();
                gCtx.arc(p.x, p.y, isLock ? 13 : 16, 0, 2 * Math.PI);

                if (isDeadlocked) {
                    gCtx.fillStyle = '#ef4444';
                    gCtx.strokeStyle = '#ffffff';
                } else if (isLock) {
                    gCtx.fillStyle = '#f59e0b';
                    gCtx.strokeStyle = '#fef3c7';
                } else {
                    gCtx.fillStyle = '#38bdf8';
                    gCtx.strokeStyle = '#ffffff';
                }
                gCtx.lineWidth = 2.0;
                gCtx.fill();
                gCtx.stroke();

                // Node label text
                gCtx.fillStyle = '#f1f5f9';
                gCtx.font = '13px "JetBrains Mono", monospace';
                gCtx.textAlign = 'center';
                const labelText = isLock ? n.label.replace('Resource_', '') : (n.label || `PID ${n.pid}`);
                gCtx.fillText(labelText.substring(0, 16), p.x, p.y + 26);
            });
        }

        function filterProcesses() {
            const search = (document.getElementById('procSearch').value || '').toLowerCase();
            const tbody = document.getElementById('procTableBody');

            const filtered = latestTopProcesses.filter(p => 
                p.name.toLowerCase().includes(search) || String(p.pid).includes(search)
            );

            if (filtered.length === 0) {
                tbody.innerHTML = '<tr><td colspan="7" class="empty-placeholder">No matching processes found</td></tr>';
                return;
            }

            tbody.innerHTML = filtered.map(p => {
                const locksHeld = p.locks_held && p.locks_held.length > 0 ? p.locks_held.join(', ') : '-';
                const locksWait = p.locks_waiting && p.locks_waiting.length > 0 ? `<span style="color: #f87171;">${p.locks_waiting.join(', ')}</span>` : '-';

                return `
                    <tr>
                        <td style="color: var(--accent-blue);">${p.pid}</td>
                        <td><strong>${p.name}</strong> ${p.is_daemon ? '<span style="color: var(--text-dim); font-size: 0.72rem;">(sys)</span>' : ''}</td>
                        <td style="color: ${p.cpu > 50 ? 'var(--accent-red)' : 'var(--text-main)'};">${p.cpu.toFixed(1)}%</td>
                        <td>${p.mem_mb}</td>
                        <td>${locksHeld}</td>
                        <td>${locksWait}</td>
                        <td>${p.nice}</td>
                    </tr>
                `;
            }).join('');
        }

        async function injectChaos(scenario) {
            await fetch('/api/chaos/inject', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ scenario: scenario })
            });
        }

        async function toggleAutoHeal() {
            await fetch('/api/settings/toggle-healing', { method: 'POST' });
        }

        async function toggleDryRun() {
            await fetch('/api/settings/toggle-dry-run', { method: 'POST' });
        }

        function triggerManualHeal() {
            if (ws && ws.readyState === WebSocket.OPEN) {
                ws.send(JSON.stringify({ action: 'HEAL_NOW' }));
            }
        }

        window.onload = connectWebSocket;
    </script>
</body>
</html>
"""
