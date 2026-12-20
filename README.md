# Self-Healing OS Resource Manager with Process Recovery Score (PRS) Engine

[![Python Version](https://img.shields.io/badge/python-3.12%20%7C%203.13%20%7C%203.14-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.141+-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![NetworkX](https://img.shields.io/badge/NetworkX-3.6+-blue.svg)](https://networkx.org/)
[![Package Manager: uv](https://img.shields.io/badge/package%20manager-uv-de5fe9.svg)](https://github.com/astral-sh/uv)
[![Patent Angle](https://img.shields.io/badge/Patent%20Angle-Claims%201--8%20(G06F%209%2F46)-orange.svg)](docs/PATENT_CLAIMS.md)
[![License](https://img.shields.io/badge/license-Academic%20%2F%20Research-green.svg)](#-license)

An autonomous, dependency-aware operating system resource manager that continuously monitors system-wide telemetry, resource contention, and synchronization primitives. When concurrency deadlocks, memory thrashing, CPU starvation, I/O saturation, or priority inversions occur, the engine calculates a patent-novel multi-dimensional **Process Recovery Score (PRS)** and dispatches **progressive, tiered remediation actions** (CFS Throttle $\to$ Renice $\to$ SIGSTOP $\to$ SIGTERM $\to$ SIGKILL) to restore stability while strictly minimizing collateral damage to client sockets, child processes, and accumulated computational progress.

---

## 📑 Table of Contents

- [🌟 The Core Problem & The PRS Innovation](#-the-core-problem--the-prs-innovation)
  - [Deficiencies of Traditional Operating Systems](#deficiencies-of-traditional-operating-systems)
  - [The Process Recovery Score (PRS) Paradigm](#the-process-recovery-score-prs-paradigm)
- [🏗️ Architectural Framework](#️-architectural-framework)
  - [System Architecture Diagram](#system-architecture-diagram)
  - [Subsystem Breakdown](#subsystem-breakdown)
- [📐 Mathematical Formulation of PRS](#-mathematical-formulation-of-prs)
  - [Component 1: Resource Yield Function $Y(P_i)$](#component-1-resource-yield-function-ypi)
  - [Component 2: Collateral Damage & Dependency Impact $D(P_i)$](#component-2-collateral-damage--dependency-impact-dpi)
  - [Component 3: Computational Work & Restart Cost $R(P_i)$](#component-3-computational-work--restart-cost-rpi)
  - [Component 4: Cycle Disruption Efficiency $C(P_i)$](#component-4-cycle-disruption-efficiency-cpi)
  - [Component 5: Intrinsic System Criticality $K(P_i)$](#component-5-intrinsic-system-criticality-kpi)
  - [Composite Objective Optimization Function](#composite-objective-optimization-function)
  - [Action Disruption Multiplier $\mu(a)$](#action-disruption-multiplier-mua)
- [🔍 Multi-Anomaly Detection Engine](#-multi-anomaly-detection-engine)
- [🛡️ Progressive Tiered Self-Healing Hierarchy](#️-progressive-tiered-self-healing-hierarchy)
- [🧪 Comparative Benchmark Results](#-comparative-benchmark-results)
- [🖥️ Dual User Interfaces](#️-dual-user-interfaces)
  - [1. Real-Time Web Dashboard (FastAPI + WebSockets + HTML5 Canvas)](#1-real-time-web-dashboard-fastapi--websockets--html5-canvas)
  - [2. Live Rich Terminal Interface (CLI)](#2-live-rich-terminal-interface-cli)
- [🔌 REST API & WebSocket Protocol](#-rest-api--websocket-protocol)
- [📂 Project Organization](#-project-organization)
- [⚙️ Configuration & Environment Variables](#️-configuration--environment-variables)
- [🚀 Quickstart & Getting Started](#-quickstart--getting-started)
- [📜 Patent Specification & Formal Claims](#-patent-specification--formal-claims)
- [👨‍💻 Author & Academic Context](#-author--academic-context)

---

## 🌟 The Core Problem & The PRS Innovation

### Deficiencies of Traditional Operating Systems

Modern general-purpose operating systems (Linux, Unix, Windows) handle concurrency failures and resource exhaustion through crude, destructive heuristics:

```
Traditional OS Approach:
┌───────────────────────────┐      ┌───────────────────────────────┐
│ User-Space Deadlock       │ ───► │ "Ostrich Algorithm"           │ ───► Indefinite Stalls / Unresponsive Systems
│ (Mutexes, RWLocks, IPC)   │      │ Ignores synchronization waits │
└───────────────────────────┘      └───────────────────────────────┘

┌───────────────────────────┐      ┌───────────────────────────────┐
│ Out-of-Memory (OOM)       │ ───► │ Linux OOM-Killer              │ ───► Kills In-Memory Cache (Redis) or
│ Thrashing Condition       │      │ Points = RSS + swap + PTE     │      Master Orchestrator (Cascading Crash)
└───────────────────────────┘      └───────────────────────────────┘

┌───────────────────────────┐      ┌───────────────────────────────┐
│ Database / Watchdog       │ ───► │ Naive Deadlock Breaker        │ ───► Kills Oldest, Youngest, or First-Seen
│ Concurrency Monitors      │      │ Arbitrary Cycle Participant   │      Process, Severs 30+ Client Sockets
└───────────────────────────┘      └───────────────────────────────┘
```

1. **Deadlocks in User Space**: Operating system kernels do not maintain a directed Wait-For Graph (WFG) for user-space synchronization primitives. Concurrency deadlocks are met with the **"Ostrich algorithm"** (sticking one's head in the sand). Threads remain stalled indefinitely until an administrator manually identifies and kills processes with `kill -9`.
2. **The Linux OOM-Killer Heuristic**: The standard kernel `oom_badness()` function calculates a scalar score predominantly based on raw memory footprint (`points = RSS + swap + PTE`) biased by a static `oom_score_adj`. It is entirely blind to:
   - Process hierarchy DAGs (parent-child dependencies).
   - Active network connections and open IPC sockets.
   - Lock propagation chains.
   - Accumulated hours of non-idempotent computational progress.
   Consequently, when an ephemeral worker causes a memory leak, the OOM-killer frequently terminates the high-memory in-memory database (e.g., Redis) or the master microservice orchestrator, inducing a catastrophic cascading system failure.
3. **Database / Watchdog Breakers**: Where deadlock breaking is attempted, commercial solutions terminate the *youngest* transaction, the *oldest* transaction, or the *first-encountered* process in the cycle, disregarding downstream collateral disruption.

### The Process Recovery Score (PRS) Paradigm

Instead of scalar termination, the **Process Recovery Score (PRS)** evaluates every candidate process through a multi-parametric objective function balancing immediate resource yield against total systemic destruction:

$$\text{PRS} \propto \frac{\text{Resource Yield } \times \text{Cycle Disruption Efficiency}}{\text{Collateral Damage } + \text{Restart \& Work Loss } + \text{System Criticality}}$$

- **Dependency-Aware**: Traverses the parent-child DAG and IPC graphs to protect orchestrators and servers with active dependents.
- **Cycle Beneficiary Filtering (Patent Claim 3)**: When resolving deadlocks, processes blocked behind a candidate *inside* the deadlock cycle are recognized as **beneficiaries** who will be liberated, not collateral victims.
- **Minimum-Disruption Cycle Disruption (Patent Claim 4)**: Solves a weighted Minimum Feedback Vertex Set (FVS) heuristic so that interrupting a single process that intersects multiple active deadlock cycles is mathematically prioritized.
- **Non-Destructive First (Patent Claim 5)**: Deprioritizes or throttles processes before escalating to process termination.

---

## 🏗️ Architectural Framework

### System Architecture Diagram

```
                             ┌───────────────────────────────────────┐
                             │           Operating System            │
                             │  /proc Telemetry & psutil Interface   │
                             │  Lock Registry (Mutex / RWLock / IPC) │
                             └───────────────────┬───────────────────┘
                                                 │ Continuous Polling
                                                 ▼
                             ┌───────────────────────────────────────┐
                             │     Continuous Telemetry Collector    │
                             │   - Per-process CPU, RSS, VMS, FDs    │
                             │   - Network sockets, Uptime, Nice     │
                             │   - Lock states: Acquired & Waiting   │
                             └───────────────────┬───────────────────┘
                                                 │ Process & Lock Snapshots
                                                 ▼
                             ┌───────────────────────────────────────┐
                             │      Dynamic Graph Engine (NetworkX)  │
                             │   - Bipartite Resource Allocation (RAG)│
                             │   - Directed Wait-For Graph (WFG)     │
                             │   - Parent-Child Hierarchy DAG        │
                             │   - IPC Communication Graph           │
                             └──────────┬─────────────────┬──────────┘
                                        │                 │
            Topology & Wait-For Cycles  │                 │ Subgraph Traversal
                                        ▼                 ▼
┌───────────────────────────────────────────────┐ ┌───────────────────────────────────────────────┐
│        Multi-Anomaly Detection Engine         │ │        Process Recovery Score (PRS) Core      │
│ - Deadlock Cycles (Tarjan / Johnson Cycles)   │ │ 1. Resource Yield: Y(Pi)                      │
│ - CPU Starvation (Sys CPU >= 85%)             │ │ 2. Collateral Damage: D(Pi)                   │
│ - Rogue CPU Hog (Proc CPU >= 75%)             │ │ 3. Computational Work Loss: R(Pi)             │
│ - Memory Pressure & OOM Thrashing (>= 85%)    │ │ 4. Cycle Disruption Efficiency: C(Pi)         │
│ - Disk I/O Saturation (Wait >= 40%)           │ │ 5. System Criticality & Daemon Guard: K(Pi)   │
│ - Priority Inversion (Low-nice blocking High) │ │ Evaluates Candidate Scores & Optimal Targets  │
└───────────────────────┬───────────────────────┘ └───────────────────────┬───────────────────────┘
                        │                                                 │
                        │ Anomaly Triggers                                │ Optimal (P*, a*)
                        └───────────────────────┬─────────────────────────┘
                                                ▼
                             ┌───────────────────────────────────────┐
                             │   Tiered Self-Healing Dispatcher      │
                             │   Level 1: THROTTLE_CFS               │
                             │   Level 2: RENICE_LOW (Nice +10)      │
                             │   Level 3: SUSPEND_SIGSTOP            │
                             │   Level 4: GRACEFUL_SIGTERM + Cleanup │
                             │   Level 5: FORCE_SIGKILL (Fallback)   │
                             └──────────┬─────────────────┬──────────┘
                                        │                 │
                Audit Records & Plans   │                 │ Real-Time Broadcast
                                        ▼                 ▼
       ┌─────────────────────────────────────────┐ ┌─────────────────────────────────────────┐
       │     Interactive Web Dashboard           │ │       Rich Live Terminal CLI            │
       │   - Live HTML5 Canvas RAG / WFG         │ │   - Header System Metrics Gauges        │
       │   - Real-time Sparklines (CPU/RAM/IO)   │ │   - Top Process Resource Table          │
       │   - 1-Click Chaos Simulation Sandbox    │ │   - Remediation History & Saved Work    │
       │   - PRS vs OS Baseline Audit Feed       │ │   - Instant In-Terminal Live Refresh    │
       └─────────────────────────────────────────┘ └─────────────────────────────────────────┘
```

### Subsystem Breakdown

1. **Continuous Telemetry Collector (`os_healer.core.collector`)**:
   - Gathers high-frequency system and per-process telemetry from `/proc`, `psutil`, and an in-memory `LockRegistry`.
   - Tracks CPU utilization, physical RSS, virtual memory, thread count, open file descriptors, active internet sockets, accumulated CPU execution time, uptime, and nice priorities.
   - Models lock ownership, acquisition timestamps, and waiting queues across mutexes, read-write locks, file locks, and synthetic IPC barriers.

2. **Dependency Graph Engine (`os_healer.core.graph_engine`)**:
   - **Resource Allocation Graph (RAG)**: Bipartite directed graph containing process nodes ($P_i$) and resource lock nodes ($R_k$), with edges for allocations ($R_k \to P_i$, `HOLDS`) and requests ($P_i \to R_k$, `WAITS_FOR`).
   - **Wait-For Graph (WFG)**: Process-to-process directed graph ($P_{waiter} \to P_{holder}$) utilized for cycle detection.
   - **Hierarchy DAG**: Models process lineage (`ppid` $\to$ `pid`) for downstream subtree blast radius calculation.
   - **IPC Graph**: Undirected graph modeling active inter-process communication channels.

3. **Multi-Anomaly Detection Engine (`os_healer.core.detector`)**:
   - Employs Tarjan's / NetworkX simple cycle algorithms to identify circular lock waits.
   - Checks threshold crossing for system-wide CPU starvation, rogue single-process CPU spinners, RAM exhaustion, swap thrashing, disk I/O wait saturation, and priority inversion states.

4. **Process Recovery Score (PRS) Engine (`os_healer.core.prs_engine`)**:
   - Evaluates candidate processes involved in an anomaly and computes a multi-attribute utility score.
   - Selects the target process ($P^*$) and least disruptive remediation action ($a^*$) that maximizes recovery efficiency while penalizing systemic collateral damage.

5. **Tiered Self-Healing Dispatcher (`os_healer.core.healer`)**:
   - Executes progressive interventions on the selected process:
     - Clamps CPU quota via cgroups/nice (`THROTTLE_CFS`).
     - Deprioritizes CPU scheduling priority (`RENICE_LOW`).
     - Pauses execution (`SUSPEND_SIGSTOP`).
     - Sends polite termination signal (`GRACEFUL_SIGTERM`) and triggers lock release cleanup.
     - Falls back to hard termination (`FORCE_SIGKILL`) if unresponsive.
   - Records full remediation audit records with baseline comparisons.

6. **Baseline Comparison Engine (`os_healer.core.baseline`)**:
   - Simulates industry-standard heuristics (Linux OOM-Killer max RSS rule and naive first-encountered deadlock breaker) side-by-side with PRS to quantify saved dependents and preserved compute hours.

---

## 📐 Mathematical Formulation of PRS

Let $\mathcal{P} = \{P_1, P_2, \dots, P_n\}$ be the set of active processes in the system.  
Let $\mathcal{G} = (\mathcal{V}, \mathcal{E})$ represent the Resource Allocation & Process Dependency Graph, where $\mathcal{V} = \mathcal{P} \cup \mathcal{R}$.

### Component 1: Resource Yield Function $Y(P_i)$

Quantifies the systemic relief gained across CPU, memory, disk I/O, and released lock primitives:

$$Y(P_i) = w_{cpu} \cdot \left(\frac{CPU_i}{100.0}\right) + w_{mem} \cdot \left(\frac{RSS_i}{RAM_{total}}\right) + w_{io} \cdot \min\left(1.0, \frac{IO_i}{IO_{max}}\right) + w_{lock} \cdot \left(\frac{|LocksHeld(P_i)|}{\max(1, Locks_{total})}\right)$$

Where $IO_i = ReadBytesSec_i + WriteBytesSec_i$ and $IO_{max} = 50\text{ MB/s}$.

> **Dynamic Anomaly Weight Adaptation**:
> The engine dynamically adapts weight parameters based on the detected anomaly type:
> - For `CPU_STARVATION` or `ROGUE_PROCESS`: $w_{cpu} \leftarrow 2.0 \times w_{cpu}$
> - For `OOM_THRASHING`: $w_{mem} \leftarrow 2.5 \times w_{mem}$
> - For `IO_SATURATION`: $w_{io} \leftarrow 2.0 \times w_{io}$
> - For `DEADLOCK`: $w_{lock} \leftarrow 3.0 \times w_{lock}$

### Component 2: Collateral Damage & Dependency Impact $D(P_i)$

Evaluates the cascading disruption to downstream child processes, open network connections, file handles, and IPC peers:

$$D(P_i) = \omega_{dep} \cdot |Dependents(P_i)| + 0.4 \cdot |Sockets(P_i)| + 0.05 \cdot |FDs(P_i)| + 1.2 \cdot |Children(P_i)|$$

> **The Cycle Beneficiary Exclusion Principle (Patent Claim 3)**:
> If an anomaly is a circular deadlock, calculating $Dependents(P_i)$ **excludes** all processes participating in the deadlock cycle $\mathcal{C}$. Processes waiting on $P_i$ inside the cycle are unblocked by its intervention; classifying them as collateral damage would improperly penalize cycle resolution.

### Component 3: Computational Work & Restart Cost $R(P_i)$

Penalizes the destruction of accumulated execution time and stateful service progress:

$$R(P_i) = 0.5 \cdot \log(1 + Uptime_i) + 1.0 \cdot \min\left(10.0, 10.0 \cdot \frac{CPUTimeAcc_i}{\max(1.0, Uptime_i)}\right) + 2.0 \cdot W_{restart}(P_i)$$

- Stateless, newly-spawned workers ($Uptime \to 0$, $CPUTime \to 0$) have $R(P_i) \to 0$.
- Stateful services (databases, caches, hours of CPU compute) produce high $R(P_i)$, strongly disincentivizing their termination.

### Component 4: Cycle Disruption Efficiency $C(P_i)$

Evaluates the proportion of distinct active deadlock cycles broken by intervening on process $P_i$:

$$C(P_i) = \frac{|\{c \in \mathcal{C} \mid P_i \in c\}|}{|\mathcal{C}|}$$

Intervening on a bridge process that participates in multiple intersecting cycles breaks all of them simultaneously, yielding maximum cycle disruption efficiency.

### Component 5: Intrinsic System Criticality $K(P_i)$

Incorporates operating system nice values and daemon safeguards:

$$K(P_i) = \max\left(0, \frac{20 - Nice_i}{10.0}\right) \cdot \omega_{k}$$

Protected daemons (`systemd`, `sshd`, `Xorg`, `os-healer`, PIDs $\{0, 1, 2\}$) are hard-guarded: their PRS is automatically clamped to $0.0$, preventing automated termination under any circumstance.

### Composite Objective Optimization Function

For an evaluated candidate process $P_i$ and candidate remediation action $a$:

$$\mathcal{S}(P_i, a) = 100 \times \frac{Y(P_i) \cdot (1.0 + \omega_c \cdot C(P_i))^{\mathbb{I}_{deadlock}}}{1.0 + \mu(a) \cdot \left( D(P_i) + \omega_r \cdot R(P_i) + K(P_i) \right)}$$

Where:
- $\mathbb{I}_{deadlock} = 1$ if the anomaly is a circular deadlock, $0$ otherwise.
- $\mu(a) \in (0, 1]$ is the **Action Disruption Multiplier**.
- $\omega_c = 2.5, \omega_r = 0.8, \omega_k = 2.0$ (configurable via settings).

The optimal recovery decision $(P^*, a^*)$ is determined via:

$$(P^*, a^*) = \arg\max_{P_i \in \text{Candidates}} \mathcal{S}(P_i, a)$$

### Action Disruption Multiplier $\mu(a)$

Different remediation actions carry differing degrees of systemic violence. The disruption multiplier scales the penalty denominator:

| Remediation Action Tier | Multiplier $\mu(a)$ | Disruption Level | Target Anomaly Suitability |
| :--- | :---: | :--- | :--- |
| **`THROTTLE_CFS`** | `0.10` | Negligible | General CPU starvation, moderate overload |
| **`RENICE_LOW`** | `0.15` | Minimal (reversible) | Rogue CPU spinner, unthrottled worker |
| **`SUSPEND_SIGSTOP`** | `0.35` | Moderate (reversible) | Priority inversion, temporary resource hog |
| **`RELEASE_LOCK`** | `0.50` | Targeted | Lock manager intervention |
| **`GRACEFUL_SIGTERM`** | `0.85` | High (state flush) | Deadlocks, runaway memory leaks |
| **`FORCE_SIGKILL`** | `1.00` | Maximum (destructive)| Unresponsive or zombie processes |

---

## 🔍 Multi-Anomaly Detection Engine

The detection engine (`os_healer.core.detector`) evaluates the telemetry stream on every polling tick:

| Anomaly Type | Severity | Trigger Criteria | Diagnostic Data Captured |
| :--- | :--- | :--- | :--- |
| **`DEADLOCK`** | `CRITICAL` | Directed cycle detected in Wait-For Graph ($|Cycles| \ge 1$) | Cycle paths, involved PIDs, contested lock IDs |
| **`CPU_STARVATION`** | `HIGH` | Total system CPU $\ge 85.0\%$ | Top consuming PIDs, system-wide utilization |
| **`ROGUE_PROCESS`** | `HIGH` | Single non-daemon process CPU $\ge 75.0\%$ | Offending PID, individual CPU percentage |
| **`OOM_THRASHING`** | `CRITICAL` / `HIGH` | System RAM $\ge 85.0\%$ or Swap $\ge 60.0\%$ | RAM/Swap percentage, top memory consumers |
| **`IO_SATURATION`** | `MEDIUM` | Disk I/O wait $\ge 40.0\%$ | I/O wait %, disk read/write throughput rates |
| **`PRIORITY_INVERSION`** | `MEDIUM` | Low-priority holder ($nice_{holder}$) blocks high-priority waiter ($nice_{waiter} < nice_{holder} - 5$) | Holder PID, waiter PID, contested lock ID |

---

## 🛡️ Progressive Tiered Self-Healing Hierarchy

Remediation follows a strict policy of **minimum-sufficient intervention**:

```
                         Anomaly Detected
                                │
                 Is it a non-fatal CPU hog?
                 ├─── Yes ──► [TIER 1: RENICE_LOW / THROTTLE_CFS]
                 │            Apply nice +10 / clamp CFS bandwidth
                 │            (Non-destructive, 0 work lost)
                 │
                 Is it a priority inversion?
                 ├─── Yes ──► [TIER 2: SUSPEND_SIGSTOP]
                 │            Pause low-priority holder until high-priority finishes
                 │
                 Is it a circular deadlock or runaway OOM?
                 └─── Yes ──► [TIER 3: GRACEFUL_SIGTERM]
                              Calculate PRS for all cycle/memory candidates
                              Target selected process with maximum PRS
                              Release held locks to unblock waiters
                                     │
                             Did process exit?
                             ├─── Yes ──► Complete (Anomalies Cleared)
                             └─── No  ──► [TIER 4: FORCE_SIGKILL]
```

---

## 🧪 Comparative Benchmark Results

The benchmark suite (`os_healer.simulation.scenario`) executes 5 reproducible chaos experiments, contrasting PRS against the default Linux kernel OOM-killer and naive first-encountered deadlock breaker:

```bash
uv run os-healer benchmark
```

| Scenario Name | Injected Failure State | Traditional OS Baseline Action | Novel PRS Engine Action | Collateral Preserved | Compute Work Saved | Superiority Verdict |
| :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| **Microservices Deadlock** | Circular mutex wait between `api_gateway`, `payment_svc`, and `inventory_batch_worker` | Kills `api_gateway` (first seen in cycle) | Gracefully terminates `inventory_batch_worker` (PID 8003) | **+3 dependents** | **175.0s CPU** | **Master Orchestrator Preserved** |
| **Dining Philosophers** | 5 philosophers locked in circular fork wait | Arbitrary termination of Philosopher 0 | Terminates philosopher with lowest restart cost | **All forks freed** | Optimal cycle break | **Cycle Resolved Cleanly** |
| **Memory Leak Storm** | High memory exhaustion: `redis_cache_store` (30% RAM, 24h uptime) vs `leaky_image_converter` (60% RAM, 45s uptime) | Linux OOM kills `redis_cache_store` due to high RSS | Gracefully terminates `leaky_image_converter` (PID 8502) | **50 sockets preserved** | **3600.0s CPU** | **Zero Client Disconnection** |
| **Rogue CPU Spinner** | Single runaway computation loop utilizing 98.5% CPU | Destructive manual `kill -9` or CPU thermal throttle | Deprioritizes process via `RENICE_LOW` (nice +10) | **0 work destroyed** | Full computation retained | **CPU Capacity Liberated** |
| **Priority Inversion** | Background disk sync ($nice = 18$) holds mutex needed by Real-Time Audio DSP ($nice = -15$) | Unresolved thread starvation (audio glitching) | Temporarily suspends background task via `SUSPEND_SIGSTOP` | **Real-Time Thread Unblocked** | Non-destructive | **Contention Eliminated** |

---

## 🖥️ Dual User Interfaces

### 1. Real-Time Web Dashboard (FastAPI + WebSockets + HTML5 Canvas)

Launch the web dashboard:
```bash
uv run os-healer web
```
Navigate to **`http://127.0.0.1:8765`** in any browser.

#### Features:
- **Interactive Topology Graph Canvas**: Renders the dynamic Bipartite Resource Allocation and Wait-For Graph.
  - Cyan Nodes: Active Operating System Processes.
  - Amber Nodes: In-flight Mutexes, Locks, and IPC Semaphores.
  - Red Nodes: Stalled Processes participating in detected circular deadlocks.
  - Directed Arrows: Shows `HOLDS` and `WAITS_FOR` relationships in real time.
- **High-Frequency Sparklines**: 30-sample rolling sparklines for CPU Utilization, RAM Consumption, Disk I/O Throughput, and Active Deadlock Cycles.
- **Chaos Injection Sandbox**: One-click injection of all 5 synthetic failure scenarios with instantaneous self-healing feedback.
- **Live Controls**: Interactive toggles for **Auto-Heal** (Enabled/Disabled), **Mode** (Live Signals vs Dry-Run Simulation), and manual **Evaluate & Heal Now**.
- **Process Telemetry Explorer**: Filterable process monitor displaying CPU %, RAM MB, Locks Held, Locks Waiting, and Nice values.
- **Remediation Audit Trail**: Detailed breakdown of every PRS decision showing Yield, Collateral Damage, Restart Cost, and empirical superiority over Linux baselines.

### 2. Live Rich Terminal Interface (CLI)

For headless or terminal environments:
```bash
uv run os-healer cli
```

#### Features:
- Rendered using `rich.live.Live` with smooth multi-column layout.
- Real-time header metrics: CPU, RAM, Swap, I/O Wait, Active Process count.
- Dynamic table of top resource consumers and active lock holders.
- Live stream of autonomous remediation plans, target PIDs, PRS scores, and preserved dependents.

---

## 🔌 REST API & WebSocket Protocol

The application exposes a complete REST API and WebSocket stream:

### REST Endpoints

| Method | Endpoint | Description | Request / Response |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Serves the single-page HTML5 Web Dashboard | HTML response |
| `GET` | `/api/status` | Current engine telemetry and remediation statistics | `{"status": "online", "auto_healing": true, "dry_run": false, "total_active_anomalies": 0, ...}` |
| `POST` | `/api/chaos/inject` | Injects synthetic chaos workload | Request: `{"scenario": "microservice_deadlock"}` (or `dining_philosophers`, `memory_leak_thrash`, `rogue_cpu_spinner`, `priority_inversion`, `clear`) |
| `POST` | `/api/settings/toggle-healing` | Toggles automatic self-healing remediation on/off | `{"enable_live_healing": true/false}` |
| `POST` | `/api/settings/toggle-dry-run` | Toggles dry-run mode (simulate vs real signals) | `{"dry_run": true/false}` |

### WebSocket Protocol (`/ws`)

Connect via `ws://127.0.0.1:8765/ws`. The server broadcasts real-time telemetry every polling interval:

```json
{
  "timestamp": 1731600000.12,
  "system": {
    "cpu_total_percent": 42.5,
    "ram_percent": 68.2,
    "swap_percent": 12.0,
    "io_read_bytes_sec": 1048576.0,
    "io_write_bytes_sec": 524288.0,
    "io_wait_percent": 1.2,
    "total_processes": 142
  },
  "anomalies": [
    {
      "event_id": "a1b2c3d4",
      "anomaly_type": "DEADLOCK",
      "severity": "CRITICAL",
      "involved_pids": [8002, 8003],
      "cycle_paths": [[8002, 8003]]
    }
  ],
  "active_cycles": [[8002, 8003]],
  "recent_plans": [
    {
      "plan_id": "e5f6g7h8",
      "anomaly_type": "DEADLOCK",
      "selected_target": {
        "pid": 8003,
        "process_name": "inventory_batch_worker",
        "composite_prs": 84.21,
        "recommended_action": "GRACEFUL_SIGTERM"
      },
      "baseline_comparison": {
        "damage_reduction_dependents": 3,
        "work_saved_cpu_seconds": 175.0
      }
    }
  ],
  "graph": {
    "nodes": [...],
    "edges": [...]
  }
}
```

**Client-to-Server Messages**:
- Send `{"action": "HEAL_NOW"}` over the WebSocket to force an immediate anomaly evaluation and remediation dispatch.

---

## 📂 Project Organization

```
osds-cp/
├── pyproject.toml                     # uv project configuration, dependencies, and CLI script entrypoint
├── README.md                          # Comprehensive architectural and user documentation
├── docs/
│   ├── PATENT_SPECIFICATION.md        # Mathematical derivations, objective formulations, and system architecture
│   └── PATENT_CLAIMS.md               # Formal patent claims (Claims 1 through 8, G06F 9/46 & G06F 11/07)
├── src/
│   └── os_healer/
│       ├── __init__.py                # Package initialization & version metadata
│       ├── config.py                  # Pydantic-Settings: thresholds, weights, and process guards
│       ├── main.py                    # Unified CLI entrypoint (web, cli, benchmark)
│       ├── models/                    # Strict Pydantic schemas
│       │   ├── telemetry.py           # SystemMetrics, ProcessTelemetry, LockResource
│       │   ├── anomaly.py             # AnomalyType, SeverityLevel, AnomalyEvent
│       │   ├── recovery.py            # ProcessRecoveryScore, ScoreBreakdown, RemediationPlan
│       │   └── graph.py               # GraphNode, GraphEdge, GraphSnapshot
│       ├── core/                      # Autonomous self-healing core engines
│       │   ├── collector.py           # /proc & psutil continuous sampler + LockRegistry
│       │   ├── graph_engine.py        # NetworkX dynamic RAG, WFG, and cycle detector
│       │   ├── detector.py            # Multi-anomaly detection engine
│       │   ├── prs_engine.py          # Multi-dimensional Process Recovery Score algorithm
│       │   ├── baseline.py            # Linux OOM killer & naive deadlock breaker comparison models
│       │   └── healer.py              # Tiered remediation dispatcher (CFS, Renice, SIGSTOP, SIGTERM, SIGKILL)
│       ├── simulation/                # Chaos testing & verification sandbox
│       │   ├── chaos.py               # Injected synthetic failure generators
│       │   └── scenario.py            # Automated benchmark scenario runner
│       └── ui/                        # Presentation layers
│           ├── web_app.py             # FastAPI server, WebSocket manager, and embedded HTML5 Dashboard
│           └── cli.py                 # Rich Terminal live layout
└── tests/
    ├── test_collector_and_graph.py    # Tests for telemetry sampling, RAG/WFG building, and cycle detection
    ├── test_detector.py               # Tests for deadlock, CPU hog, and priority inversion detection
    ├── test_prs_and_healing.py        # Tests for PRS score computation, orchestrator sparing, and lock release
    └── test_simulation.py             # Full end-to-end integration tests across all chaos scenarios
```

---

## ⚙️ Configuration & Environment Variables

All settings can be customized via environment variables with the `HEALER_` prefix (managed via Pydantic `BaseSettings` in `src/os_healer/config.py`):

| Setting Key | Environment Variable | Default Value | Description |
| :--- | :--- | :---: | :--- |
| `DRY_RUN` | `HEALER_DRY_RUN` | `false` | When true, simulates actions without modifying host processes |
| `ENABLE_LIVE_HEALING` | `HEALER_ENABLE_LIVE_HEALING` | `true` | When true, automatically remediates detected anomalies |
| `POLL_INTERVAL_SECONDS` | `HEALER_POLL_INTERVAL_SECONDS` | `1.0` | Telemetry collection and evaluation period |
| `CPU_CRITICAL_PERCENT` | `HEALER_CPU_CRITICAL_PERCENT` | `85.0` | System-wide CPU utilization threshold for starvation |
| `PROCESS_CPU_HOG_PERCENT`| `HEALER_PROCESS_CPU_HOG_PERCENT` | `75.0` | Single process CPU usage threshold |
| `RAM_CRITICAL_PERCENT` | `HEALER_RAM_CRITICAL_PERCENT` | `85.0` | System RAM usage threshold for OOM warning |
| `SWAP_CRITICAL_PERCENT` | `HEALER_SWAP_CRITICAL_PERCENT` | `60.0` | Swap usage threshold indicating thrashing |
| `IO_WAIT_CRITICAL_PERCENT`| `HEALER_IO_WAIT_CRITICAL_PERCENT` | `40.0` | Disk I/O wait threshold indicating disk saturation |
| `WEIGHT_CPU_YIELD` | `HEALER_WEIGHT_CPU_YIELD` | `0.25` | Resource yield weight for CPU |
| `WEIGHT_MEM_YIELD` | `HEALER_WEIGHT_MEM_YIELD` | `0.35` | Resource yield weight for Memory |
| `WEIGHT_IO_YIELD` | `HEALER_WEIGHT_IO_YIELD` | `0.15` | Resource yield weight for Disk I/O |
| `WEIGHT_LOCK_YIELD` | `HEALER_WEIGHT_LOCK_YIELD` | `0.25` | Resource yield weight for Released Locks |
| `WEIGHT_DEPENDENCY_DAMAGE`| `HEALER_WEIGHT_DEPENDENCY_DAMAGE` | `1.5` | Penalty weight for downstream dependent disruption |
| `WEIGHT_RESTART_COST` | `HEALER_WEIGHT_RESTART_COST` | `0.8` | Penalty weight for uptime and compute progress loss |
| `WEIGHT_PRIORITY_CRITICALITY`| `HEALER_WEIGHT_PRIORITY_CRITICALITY` | `2.0` | Criticality weight based on nice priority |
| `WEIGHT_CYCLE_DISRUPTION`| `HEALER_WEIGHT_CYCLE_DISRUPTION` | `2.5` | Multiplier for cycle disruption efficiency in deadlocks |
| `HOST` | `HEALER_HOST` | `127.0.0.1` | Web dashboard bind host |
| `PORT` | `HEALER_PORT` | `8765` | Web dashboard bind port |

---

## 🚀 Quickstart & Getting Started

### Prerequisites
- Python 3.12+ (tested on Python 3.12, 3.13, and 3.14)
- [`uv`](https://github.com/astral-sh/uv) (recommended) or standard `pip`

### Installation

#### Option A: Using `uv` (Recommended)
```bash
# Clone or navigate to the project directory
cd osds-cp

# Install dependencies and sync virtual environment
uv sync
```

#### Option B: Using standard `python` & `pip`
```bash
cd osds-cp
python -m venv .venv

# On Linux/macOS:
source .venv/bin/activate
# On Windows:
.venv\Scripts\activate

pip install -e .
```

---

### Running the System

#### 1. Comparative Benchmark Suite
Runs all 5 comparative failure scenarios and displays the benchmark comparison table:
```bash
# With uv:
uv run os-healer benchmark

# Or directly with Python:
python -m os_healer.main benchmark
```

#### 2. Interactive Real-Time Web Dashboard
Starts the FastAPI WebSocket server and opens the dashboard:
```bash
# With uv:
uv run os-healer web

# Or with Python:
python -m os_healer.main web
```
Open **`http://127.0.0.1:8765`** in your browser.

#### 3. Live Rich Terminal CLI
Starts the multi-pane terminal live view:
```bash
# With uv:
uv run os-healer cli

# Or with Python:
python -m os_healer.main cli
```

#### 4. Executing Unit & Integration Tests
Runs the complete test suite:
```bash
# With uv:
uv run pytest

# Or with pytest:
pytest
```

---

## 📜 Patent Specification & Formal Claims

The architectural design, mathematical scoring equations, and progressive remediation hierarchy are formulated as patent claims in the [`docs/`](docs/) directory:

- **[`docs/PATENT_SPECIFICATION.md`](docs/PATENT_SPECIFICATION.md)**: Full mathematical formulation of components $Y(P_i)$, $D(P_i)$, $R(P_i)$, $C(P_i)$, $K(P_i)$, Pareto optimization, and architectural diagrams.
- **[`docs/PATENT_CLAIMS.md`](docs/PATENT_CLAIMS.md)**: Formal patent claims (Classification G06F 9/46, G06F 11/07):
  - **Claim 1 (Independent Method Claim)**: End-to-end method for autonomous OS self-healing using multi-dimensional PRS and tiered remediation.
  - **Claim 2 (Dependent Claim)**: Mathematical composition of $\mathcal{S}(P_i, a)$ balancing yield against collateral damage.
  - **Claim 3 (Dependent Claim - Cycle Beneficiary Filtering)**: Filtering out processes within a deadlock cycle from collateral damage calculation.
  - **Claim 4 (Dependent Claim - Minimum Feedback Vertex Set)**: Solving weighted FVS to eliminate intersecting deadlock cycles with minimal damage.
  - **Claim 5 (Dependent Claim - Tiered Remediation Escalation)**: Progressive hierarchy from quota throttling and nice deprioritization to polite SIGTERM and fallback SIGKILL.
  - **Claim 6 (Dependent Claim - Priority Inversion Mitigation)**: Dynamic priority inheritance and temporary process suspension.
  - **Claim 7 (Independent System Claim)**: Computing system comprising collector, graph engine, anomaly detector, PRS engine, and remediation dispatcher.
  - **Claim 8 (Independent Non-Transitory Medium Claim)**: Computer-readable medium encoding the autonomous self-healing method.

---

## 👨‍💻 Author & Academic Context

- **Author**: Dhruv ([lohar.dhruv07@gmail.com](mailto:lohar.dhruv07@gmail.com))
- **Course**: Operating Systems & Distributed Systems (OSDS) — 3rd Year Course Project (CP)
- **Institution**: Computer Science & Engineering

---

## 📜 License

Educational and Research Prototype. All rights reserved under the patent specification and claims documented herein.
