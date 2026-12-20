"""
Graph Engine for Resource Allocation Graph (RAG) and Wait-For Graph (WFG).
Detects deadlocks, analyzes dependency DAGs, and computes blast radius.
"""

import networkx as nx
from typing import Dict, List, Set, Tuple, Optional
from ..models.telemetry import ProcessTelemetry, LockResource
from ..models.graph import GraphSnapshot, GraphNode, GraphEdge


class DependencyGraphEngine:
    """
    Maintains the dynamic OS dependency graph and detects cycles/starvation.
    """
    def __init__(self):
        # Full bipartite Resource Allocation Graph (Processes + Locks + Hierarchy)
        self.rag = nx.DiGraph()
        # Direct Process-to-Process Wait-For Graph (WFG)
        self.wfg = nx.DiGraph()
        # Process Parent-Child Hierarchy DAG
        self.hierarchy_dag = nx.DiGraph()
        # IPC Communication Graph
        self.ipc_graph = nx.Graph()

    def update_graph(
        self,
        processes: List[ProcessTelemetry],
        locks: List[LockResource]
    ):
        """
        Reconstructs the graphs based on current snapshot of processes and locks.
        """
        self.rag.clear()
        self.wfg.clear()
        self.hierarchy_dag.clear()
        self.ipc_graph.clear()

        proc_map: Dict[int, ProcessTelemetry] = {p.pid: p for p in processes}

        # 1. Add process nodes
        for p in processes:
            p_node = f"P:{p.pid}"
            self.rag.add_node(
                p_node,
                node_type="PROCESS",
                pid=p.pid,
                label=p.name,
                cpu=p.cpu_percent,
                memory_mb=round(p.memory_rss_bytes / (1024 * 1024), 2),
                is_daemon=p.is_system_daemon
            )
            self.wfg.add_node(p.pid, label=p.name, cpu=p.cpu_percent, memory_mb=round(p.memory_rss_bytes / (1024 * 1024), 2))
            self.hierarchy_dag.add_node(p.pid, label=p.name)

            # Add process hierarchy edge (ppid -> pid)
            if p.ppid > 0 and p.ppid in proc_map:
                self.hierarchy_dag.add_edge(p.ppid, p.pid)
                self.rag.add_edge(f"P:{p.ppid}", p_node, relation="PARENT_OF")

            # Add IPC edges
            for peer in p.ipc_peer_pids:
                if peer in proc_map:
                    self.ipc_graph.add_edge(p.pid, peer)
                    self.rag.add_edge(p_node, f"P:{peer}", relation="IPC_WITH")

        # 2. Add resource/lock nodes and edges
        for lock in locks:
            r_node = f"R:{lock.lock_id}"
            self.rag.add_node(
                r_node,
                node_type="RESOURCE_LOCK",
                label=lock.resource_name,
                lock_type=lock.lock_type,
                holder_pid=lock.holder_pid
            )

            # Allocation edge: Lock -> Holder Process
            if lock.holder_pid and lock.holder_pid in proc_map:
                self.rag.add_edge(r_node, f"P:{lock.holder_pid}", relation="HOLDS")

            # Request edge: Waiting Process -> Lock
            for waiter_pid in lock.waiting_pids:
                if waiter_pid in proc_map:
                    self.rag.add_edge(f"P:{waiter_pid}", r_node, relation="WAITS_FOR")
                    
                    # Direct edge in Wait-For Graph: Waiter -> Holder
                    if lock.holder_pid and lock.holder_pid in proc_map and waiter_pid != lock.holder_pid:
                        self.wfg.add_edge(waiter_pid, lock.holder_pid, resource=lock.lock_id)

    def detect_deadlock_cycles(self) -> List[List[int]]:
        """
        Finds all elementary cycles in the Wait-For Graph (WFG).
        """
        try:
            cycles = list(nx.simple_cycles(self.wfg))
            return cycles
        except Exception:
            return []

    def get_cycle_participation(self, cycles: List[List[int]]) -> Dict[int, int]:
        counts: Dict[int, int] = {}
        for cycle in cycles:
            for pid in cycle:
                counts[pid] = counts.get(pid, 0) + 1
        return counts

    def compute_collateral_impact(
        self,
        target_pid: int,
        exclude_cycle_pids: Optional[Set[int]] = None
    ) -> Tuple[int, float, List[int]]:
        dependents: Set[int] = set()
        exclude = set(exclude_cycle_pids or set())
        exclude.add(target_pid)

        # 1. Downstream children in process hierarchy
        if self.hierarchy_dag.has_node(target_pid):
            descendants = nx.descendants(self.hierarchy_dag, target_pid)
            dependents.update(descendants)

        # 2. Direct IPC peers
        if self.ipc_graph.has_node(target_pid):
            for peer in self.ipc_graph.neighbors(target_pid):
                if peer not in exclude:
                    dependents.add(peer)

        # 3. Non-cycle processes blocked on target_pid
        if self.wfg.has_node(target_pid):
            for waiter in self.wfg.predecessors(target_pid):
                if waiter not in exclude:
                    dependents.add(waiter)

        dependents.difference_update(exclude)
        priority_penalty = sum(1.0 for _ in dependents)
        return len(dependents), float(priority_penalty), list(dependents)

    def export_snapshot(
        self,
        deadlocked_pids: Optional[Set[int]] = None,
        focus_active_only: bool = True
    ) -> GraphSnapshot:
        """
        Serializes current graph state into GraphSnapshot for UI / API consumption.
        Filters out disconnected background processes when focus_active_only is True
        to ensure a crystal-clear, readable topology graph.
        """
        deadlocked_set = deadlocked_pids or set()
        nodes: List[GraphNode] = []
        edges: List[GraphEdge] = []

        # Determine active nodes of interest
        active_node_ids: Set[str] = set()

        if focus_active_only:
            # 1. Include all resource locks
            for n, data in self.rag.nodes(data=True):
                if data.get("node_type") == "RESOURCE_LOCK":
                    active_node_ids.add(n)

            # 2. Include all deadlocked processes
            for pid in deadlocked_set:
                active_node_ids.add(f"P:{pid}")

            # 3. Include any node with edges (holds, waits, ipc, parent/child)
            for u, v in self.rag.edges():
                active_node_ids.add(u)
                active_node_ids.add(v)

            # 4. If active set is small/empty, add top 6 processes by CPU/Mem
            if len(active_node_ids) < 4:
                procs = [
                    (n, data) for n, data in self.rag.nodes(data=True)
                    if data.get("node_type") == "PROCESS"
                ]
                procs.sort(key=lambda x: (x[1].get("cpu", 0) + x[1].get("memory_mb", 0)), reverse=True)
                for n, _ in procs[:8]:
                    active_node_ids.add(n)
        else:
            active_node_ids = set(self.rag.nodes())

        # Subgraph extraction
        subgraph = self.rag.subgraph(active_node_ids)

        total_procs = 0
        total_locks = 0

        for n, data in subgraph.nodes(data=True):
            ntype = data.get("node_type", "PROCESS")
            pid = data.get("pid", 0)
            if ntype == "PROCESS":
                total_procs += 1
            else:
                total_locks += 1

            in_deg = subgraph.in_degree(n)
            out_deg = subgraph.out_degree(n)

            nodes.append(GraphNode(
                id=n,
                label=data.get("label", n),
                node_type=ntype,
                pid=pid,
                cpu_percent=data.get("cpu", 0.0),
                memory_mb=data.get("memory_mb", 0.0),
                is_deadlocked=(pid in deadlocked_set),
                in_degree=in_deg,
                out_degree=out_deg
            ))

        for u, v, data in subgraph.edges(data=True):
            edges.append(GraphEdge(
                source=u,
                target=v,
                relation=data.get("relation", "DEPENDS_ON"),
                weight=1.0
            ))

        cycles = self.detect_deadlock_cycles()
        cycle_str = [[f"P:{pid}" for pid in c] for c in cycles]

        return GraphSnapshot(
            nodes=nodes,
            edges=edges,
            deadlock_cycles=cycle_str,
            total_processes=total_procs,
            total_locks=total_locks
        )
