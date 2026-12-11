"""Routing on connected, bidirectional coupling graphs."""
from functools import lru_cache

from qiskit.circuit.library import SwapGate
from qiskit.transpiler import Layout, TransformationPass, TranspilerError


class ShortestPath(TransformationPass):
    """Move the first operand along a shortest path, breaking ties by site ID."""

    def __init__(self, coupling_map):
        super().__init__()
        if not coupling_map.is_connected() or not coupling_map.is_symmetric:
            raise TranspilerError("Use a connected, bidirectional coupling map.")
        self.graph = coupling_map
        self.distance = coupling_map.distance_matrix.astype(int).tolist()
        self.neighbors = [sorted(coupling_map.neighbors(i)) for i in range(coupling_map.size())]

    def moves(self, a, b):
        """All first steps from a towards b on any shortest path."""
        return [(a, n) for n in self.neighbors[a]
                if self.distance[n][b] == self.distance[a][b] - 1]

    def choose(self, a, b, layout, future):
        return self.moves(a, b)[0]

    window = 0

    def run(self, dag):
        if len(dag.qubits) != self.graph.size() or list(dag.qregs) != ["q"]:
            raise TranspilerError("Provide a full-width physical register named q.")
        output = dag.copy_empty_like()
        layout = Layout.generate_trivial_layout(dag.qregs["q"])
        nodes = list(dag.topological_op_nodes())
        pairs = [node.qargs for node in nodes if len(node.qargs) == 2 and node.name != "barrier"]
        index = 0
        for node in nodes:
            if node.op.name != "barrier":
                if node.is_control_flow() or len(node.qargs) > 2:
                    raise TranspilerError("Unroll control flow and decompose gates to 1 or 2 qubits.")
                if len(node.qargs) == 2:
                    index += 1
                    future = pairs[index:index + self.window]
                    left, right = node.qargs
                    while self.distance[layout[left]][layout[right]] > 1:
                        a, b = self.choose(layout[left], layout[right], layout, future)
                        output.apply_operation_back(SwapGate(), (dag.qubits[a], dag.qubits[b]))
                        layout.swap(a, b)
            # Only inserted SWAPs change the compiler's permutation.
            wires = [dag.qubits[layout[q]] for q in node.qargs]
            output.apply_operation_back(node.op, wires, node.cargs)

        previous = self.property_set["final_layout"]
        self.property_set["final_layout"] = (
            layout if previous is None else previous.compose(layout, dag.qubits)
        )
        return output


class LookAhead(ShortestPath):
    """Score both endpoints with a bounded search over shortest-path moves."""

    def __init__(self, coupling_map, window=8, horizon=2):
        super().__init__(coupling_map)
        if window < 1 or horizon < 1:
            raise ValueError("window and horizon must be positive")
        self.window = window
        self.horizon = horizon

    def choose(self, a, b, layout, future):
        # Keep only the sites relevant to the scoring window. Index 0 and 1
        # always track the current operands, even if they occur again later.
        sites = (a, b) + tuple(layout[q] for pair in future for q in pair)
        distance = self.distance

        def after(state, edge):
            x, y = edge
            return tuple(y if p == x else x if p == y else p for p in state)

        def options(state):
            x, y = state[:2]
            return self.moves(x, y) + self.moves(y, x)

        @lru_cache(None)
        def cost(state, remaining):
            x, y = state[:2]
            if remaining and distance[x][y] > 1:
                return min(cost(after(state, edge), remaining - 1) for edge in options(state))
            # A pair at distance d needs at least d-1 moves in isolation.
            return sum((distance[u][v] - 1) / rank
                       for rank, (u, v) in enumerate(zip(state[2::2], state[3::2]), 1))

        return min(options(sites), key=lambda edge: cost(after(sites, edge), self.horizon - 1))
