"""Common execution, measurement and correctness checks for all routers."""
from dataclasses import dataclass
from time import perf_counter_ns

from qiskit import QuantumCircuit
from qiskit.quantum_info import Operator
from qiskit.transpiler import PassManager
from qiskit.transpiler.passes import SabreSwap

from .passes import LookAhead, ShortestPath

METHODS = ("baseline", "lookahead", "sabre")


@dataclass
class Result:
    circuit: QuantumCircuit
    mapping: list[int]  # logical -> physical, including idle sites
    milliseconds: float


def route(source, graph, method="lookahead", seed=42):
    """Start at identity, padding unused sites with idle wires."""
    if source.num_qubits > graph.size():
        raise ValueError("Circuit does not fit on the device")
    padded = QuantumCircuit(graph.size(), source.num_clbits)
    padded.compose(source, inplace=True)
    factories = {
        "baseline": lambda: ShortestPath(graph),
        "lookahead": lambda: LookAhead(graph),
        "sabre": lambda: SabreSwap(graph, heuristic="decay", seed=seed, trials=1),
    }
    start = perf_counter_ns()
    manager = PassManager([factories[method]()])
    routed = manager.run(padded)
    elapsed = (perf_counter_ns() - start) / 1e6
    layout = manager.property_set["final_layout"]
    mapping = [layout[q] for q in padded.qubits]
    return Result(routed, mapping, elapsed)


def validate(result, graph):
    if sorted(result.mapping) != list(range(graph.size())):
        raise ValueError("Invalid output permutation")
    edges = set(graph.get_edges())
    for item in result.circuit.data:
        if item.operation.name == "barrier":
            continue
        sites = tuple(result.circuit.find_bit(q).index for q in item.qubits)
        if len(sites) > 2 or (len(sites) == 2 and sites not in edges):
            raise ValueError(f"Unsupported physical operation at {sites}")


def expand(circuit):
    """Benchmark inputs use CX as their sole entangler."""
    return circuit.decompose(gates_to_decompose="swap")


def equivalent(source, result):
    """Undo the output permutation on a copy, then compare full unitaries."""
    size = result.circuit.num_qubits
    if size > 8:
        raise ValueError("Exact verification limited to eight physical qubits")
    reference = QuantumCircuit(size)
    reference.compose(source, inplace=True)
    restored = result.circuit.copy()
    positions = result.mapping.copy()
    for logical, physical in enumerate(positions):
        if physical != logical:
            other = positions.index(logical)
            restored.swap(logical, physical)
            positions[other], positions[logical] = physical, logical
    # Operator(circuit) uses the actual instructions, ignoring layout metadata.
    return Operator(reference).equiv(Operator(restored))
