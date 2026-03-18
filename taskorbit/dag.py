from collections import defaultdict, deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional, Set


class NodeState(Enum):
    PENDING = "pending"
    READY = "ready"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class EdgeType(Enum):
    DEPENDENCY = "dependency"
    CONDITIONAL = "conditional"


@dataclass
class Edge:
    source: str
    target: str
    edge_type: EdgeType = EdgeType.DEPENDENCY
    condition: Optional[Callable[[Any], bool]] = None
    label: str = ""

    def evaluate_condition(self, result: Any) -> bool:
        if self.edge_type == EdgeType.DEPENDENCY:
            return True
        if self.condition is not None:
            return self.condition(result)
        return True


@dataclass
class DAGNode:
    node_id: str
    task_name: str = ""
    args: tuple = ()
    kwargs: dict = field(default_factory=dict)
    state: NodeState = NodeState.PENDING
    result: Any = None
    error: Optional[Exception] = None
    metadata: dict = field(default_factory=dict)
    priority: int = 0

    def mark_ready(self) -> None:
        self.state = NodeState.READY

    def mark_running(self) -> None:
        self.state = NodeState.RUNNING

    def mark_completed(self, result: Any = None) -> None:
        self.state = NodeState.COMPLETED
        self.result = result

    def mark_failed(self, error: Exception) -> None:
        self.state = NodeState.FAILED
        self.error = error

    def mark_skipped(self) -> None:
        self.state = NodeState.SKIPPED

    @property
    def is_terminal(self) -> bool:
        return self.state in (NodeState.COMPLETED, NodeState.FAILED, NodeState.SKIPPED)


class DAG:

    def __init__(self, name: str = ""):
        self.name = name
        self._nodes: dict[str, DAGNode] = {}
        self._edges: list[Edge] = []
        self._adjacency: dict[str, set[str]] = defaultdict(set)
        self._reverse_adjacency: dict[str, set[str]] = defaultdict(set)
        self._edge_map: dict[tuple[str, str], Edge] = {}

    def _ensure_node(self, node_or_id) -> DAGNode:
        if isinstance(node_or_id, str):
            if node_or_id not in self._nodes:
                self._nodes[node_or_id] = DAGNode(node_id=node_or_id)
            return self._nodes[node_or_id]
        if isinstance(node_or_id, DAGNode):
            if node_or_id.node_id not in self._nodes:
                self._nodes[node_or_id.node_id] = node_or_id
            return node_or_id
        raise TypeError(f"Expected str or DAGNode, got {type(node_or_id)}")

    def add_node(self, node) -> "DAG":
        self._ensure_node(node)
        return self

    def add_edge(
        self,
        source: str,
        target: str,
        edge_type: EdgeType = EdgeType.DEPENDENCY,
        condition: Optional[Callable[[Any], bool]] = None,
        label: str = "",
    ) -> "DAG":
        self._ensure_node(source)
        self._ensure_node(target)
        if source == target:
            self._adjacency[source].add(target)
            self._reverse_adjacency[target].add(source)
            return self
        edge = Edge(
            source=source,
            target=target,
            edge_type=edge_type,
            condition=condition,
            label=label,
        )
        self._edges.append(edge)
        self._adjacency[source].add(target)
        self._reverse_adjacency[target].add(source)
        self._edge_map[(source, target)] = edge
        return self

    def remove_node(self, node_id: str) -> None:
        if node_id not in self._nodes:
            raise ValueError(f"Node {node_id!r} not found")
        del self._nodes[node_id]
        self._edges = [
            e for e in self._edges
            if e.source != node_id and e.target != node_id
        ]
        targets = self._adjacency.pop(node_id, set())
        for t in targets:
            self._reverse_adjacency[t].discard(node_id)
            self._edge_map.pop((node_id, t), None)
        sources = self._reverse_adjacency.pop(node_id, set())
        for s in sources:
            self._adjacency[s].discard(node_id)
            self._edge_map.pop((s, node_id), None)

    def remove_edge(self, source: str, target: str) -> None:
        if (source, target) not in self._edge_map:
            raise ValueError(f"Edge ({source!r}, {target!r}) not found")
        del self._edge_map[(source, target)]
        self._adjacency[source].discard(target)
        self._reverse_adjacency[target].discard(source)
        self._edges = [
            e for e in self._edges
            if not (e.source == source and e.target == target)
        ]

    def get_node(self, node_id: str) -> DAGNode:
        node = self._nodes.get(node_id)
        if node is None:
            raise ValueError(f"Node {node_id!r} not found")
        return node

    def get_dependencies(self, node_id: str) -> set[str]:
        return set(self._reverse_adjacency.get(node_id, set()))

    def get_dependents(self, node_id: str) -> set[str]:
        return set(self._adjacency.get(node_id, set()))

    def has_cycle(self) -> bool:
        WHITE, GRAY, BLACK = 0, 1, 2
        color = {node_id: WHITE for node_id in self._nodes}

        def dfs(node_id: str) -> bool:
            color[node_id] = GRAY
            for neighbor in self._adjacency.get(node_id, set()):
                if color[neighbor] == GRAY:
                    return True
                if color[neighbor] == WHITE and dfs(neighbor):
                    return True
            color[node_id] = BLACK
            return False

        for node_id in self._nodes:
            if color[node_id] == WHITE:
                if dfs(node_id):
                    return True
        return False

    def topological_sort(self) -> list[str]:
        if self.has_cycle():
            raise ValueError("Cannot topologically sort a graph with cycles")
        in_degree = {node_id: 0 for node_id in self._nodes}
        for node_id in self._nodes:
            for dep in self._reverse_adjacency.get(node_id, set()):
                in_degree[node_id] += 1

        queue = deque()
        for node_id, degree in in_degree.items():
            if degree == 0:
                queue.append(node_id)

        result = []
        while queue:
            node_id = queue.popleft()
            result.append(node_id)
            for dependent in self._adjacency.get(node_id, set()):
                in_degree[dependent] -= 1
                if in_degree[dependent] == 0:
                    queue.append(dependent)

        if len(result) != len(self._nodes):
            raise ValueError("Graph has a cycle")

        return result

    def get_ready_tasks(self) -> list[str]:
        ready = []
        for node_id, node in self._nodes.items():
            if node.state != NodeState.PENDING:
                continue
            deps = self.get_dependencies(node_id)
            if not deps:
                ready.append(node_id)
                continue
            all_satisfied = True
            for dep_id in deps:
                dep_node = self._nodes[dep_id]
                edge = self._edge_map.get((dep_id, node_id))
                if edge and edge.edge_type == EdgeType.CONDITIONAL:
                    if dep_node.state == NodeState.COMPLETED:
                        if not edge.evaluate_condition(dep_node.result):
                            continue
                    elif dep_node.is_terminal:
                        continue
                    else:
                        all_satisfied = False
                        break
                else:
                    if dep_node.state != NodeState.COMPLETED:
                        all_satisfied = False
                        break
            if all_satisfied:
                ready.append(node_id)
        return sorted(ready, key=lambda nid: self._nodes[nid].priority, reverse=True)

    def mark_complete(self, node_id: str, result: Any = None) -> list[str]:
        node = self.get_node(node_id)
        node.mark_completed(result)
        newly_ready = []
        for dependent_id in self.get_dependents(node_id):
            dep_node = self._nodes[dependent_id]
            if dep_node.state != NodeState.PENDING:
                continue
            deps = self.get_dependencies(dependent_id)
            all_done = True
            for dep in deps:
                d = self._nodes[dep]
                edge = self._edge_map.get((dep, dependent_id))
                if edge and edge.edge_type == EdgeType.CONDITIONAL:
                    if not d.is_terminal:
                        all_done = False
                        break
                else:
                    if d.state != NodeState.COMPLETED:
                        all_done = False
                        break
            if all_done:
                newly_ready.append(dependent_id)
        return newly_ready

    def mark_failed(self, node_id: str, error: Exception) -> list[str]:
        node = self.get_node(node_id)
        node.mark_failed(error)
        skipped = []
        to_process = list(self.get_dependents(node_id))
        while to_process:
            dep_id = to_process.pop(0)
            dep_node = self._nodes[dep_id]
            if dep_node.is_terminal:
                continue
            edge = self._edge_map.get((node_id, dep_id))
            if edge and edge.edge_type == EdgeType.CONDITIONAL:
                continue
            dep_node.mark_skipped()
            skipped.append(dep_id)
            to_process.extend(self.get_dependents(dep_id))
        return skipped

    def validate(self) -> list[str]:
        errors = []
        if not self._nodes:
            errors.append("DAG has no nodes")
        if self.has_cycle():
            errors.append("DAG contains a cycle")
        for edge in self._edges:
            if edge.source not in self._nodes:
                errors.append(f"Edge references missing source node: {edge.source}")
            if edge.target not in self._nodes:
                errors.append(f"Edge references missing target node: {edge.target}")
        roots = [
            nid for nid in self._nodes
            if not self._reverse_adjacency.get(nid)
        ]
        if not roots and self._nodes:
            errors.append("DAG has no root nodes (possible cycle)")
        return errors

    def get_execution_order(self) -> list[str]:
        return self.topological_sort()

    def get_parallel_groups(self) -> list[list[str]]:
        if self.has_cycle():
            raise ValueError("Cannot compute parallel groups for a cyclic graph")
        in_degree = {node_id: 0 for node_id in self._nodes}
        for node_id in self._nodes:
            for dep in self._reverse_adjacency.get(node_id, set()):
                in_degree[node_id] += 1

        current_level = [nid for nid, deg in in_degree.items() if deg == 0]
        groups = []

        while current_level:
            groups.append(sorted(current_level))
            next_level = []
            for node_id in current_level:
                for dependent in self._adjacency.get(node_id, set()):
                    in_degree[dependent] -= 1
                    if in_degree[dependent] == 0:
                        next_level.append(dependent)
            current_level = next_level

        return groups

    def get_roots(self) -> list[str]:
        return [
            nid for nid in self._nodes
            if not self._reverse_adjacency.get(nid)
        ]

    def get_leaves(self) -> list[str]:
        return [
            nid for nid in self._nodes
            if not self._adjacency.get(nid)
        ]

    def subgraph(self, node_ids: set[str]) -> "DAG":
        sub = DAG(name=f"{self.name}_sub")
        for nid in node_ids:
            if nid in self._nodes:
                sub.add_node(self._nodes[nid])
        for edge in self._edges:
            if edge.source in node_ids and edge.target in node_ids:
                sub._edges.append(edge)
                sub._adjacency[edge.source].add(edge.target)
                sub._reverse_adjacency[edge.target].add(edge.source)
                sub._edge_map[(edge.source, edge.target)] = edge
        return sub

    def ancestors(self, node_id: str) -> set[str]:
        visited = set()
        stack = list(self.get_dependencies(node_id))
        while stack:
            current = stack.pop()
            if current in visited:
                continue
            visited.add(current)
            stack.extend(self.get_dependencies(current))
        return visited

    def descendants(self, node_id: str) -> set[str]:
        visited = set()
        stack = list(self.get_dependents(node_id))
        while stack:
            current = stack.pop()
            if current in visited:
                continue
            visited.add(current)
            stack.extend(self.get_dependents(current))
        return visited

    def visualize_ascii(self) -> str:
        if not self._nodes:
            return "(empty DAG)"
        groups = self.get_parallel_groups()
        lines = []
        lines.append(f"DAG: {self.name or '(unnamed)'}")
        lines.append("=" * 40)

        for level_idx, group_nodes in enumerate(groups):
            lines.append(f"Level {level_idx}:")
            for nid in group_nodes:
                node = self._nodes[nid]
                state_str = node.state.value
                deps = self.get_dependencies(nid)
                dep_str = ""
                if deps:
                    dep_str = f" <- [{', '.join(sorted(deps))}]"
                lines.append(f"  [{nid}] ({state_str}){dep_str}")
            if level_idx < len(groups) - 1:
                lines.append("    |")
                lines.append("    v")

        lines.append("=" * 40)
        lines.append(f"Nodes: {len(self._nodes)}, Edges: {len(self._edges)}")
        return "\n".join(lines)

    @property
    def node_count(self) -> int:
        return len(self._nodes)

    @property
    def edge_count(self) -> int:
        return len(self._edges)

    @property
    def is_empty(self) -> bool:
        return len(self._nodes) == 0

    @property
    def is_complete(self) -> bool:
        return all(n.is_terminal for n in self._nodes.values())

    @property
    def nodes(self) -> dict[str, DAGNode]:
        return dict(self._nodes)

    @property
    def edges(self) -> list[Edge]:
        return list(self._edges)

    def __len__(self) -> int:
        return len(self._nodes)

    def __contains__(self, node_id: str) -> bool:
        return node_id in self._nodes

    def __repr__(self) -> str:
        return f"DAG(name={self.name!r}, nodes={len(self._nodes)}, edges={len(self._edges)})"
