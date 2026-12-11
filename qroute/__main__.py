"""Compare three passes on a built-in example or an OpenQASM 2 file."""
import argparse
from pathlib import Path

from qiskit import QuantumCircuit, qasm2
from qiskit.transpiler import CouplingMap

from .cases import devices
from .engine import METHODS, equivalent, expand, route, validate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--device", choices=["small", *devices()], default="small")
    parser.add_argument("--draw", action="store_true")
    args = parser.parse_args()
    graph = devices().get(args.device, CouplingMap.from_line(6))
    if args.file:
        circuit = qasm2.load(str(args.file))
    else:
        circuit = QuantumCircuit(6)
        circuit.h(0)
        for target in [5, 1, 2, 4, 3]:
            circuit.cx(0, target)

    for item in circuit.data:
        if item.operation.name != "barrier" and len(item.qubits) >= 2 and item.operation.name != "cx":
            parser.error("Use CX as the only two-qubit gate and decompose larger gates.")
    if circuit.num_qubits > graph.size():
        parser.error("Select a larger device.")
    print("Input CX:", circuit.count_ops().get("cx", 0))
    print("method      SWAPs    CX   depth     ms   logical -> physical (including idle)")
    for name in METHODS:
        result = route(circuit, graph, name)
        validate(result, graph)
        compiled = expand(result.circuit)
        swaps = result.circuit.count_ops().get("swap", 0)
        print(f"{name:10} {swaps:6} {compiled.num_nonlocal_gates():5} {compiled.depth():7}"
              f" {result.milliseconds:6.2f}   {result.mapping}")
        if args.draw:
            print(result.circuit.draw("text", with_layout=False))
        if graph.size() <= 8 and not circuit.num_clbits and "reset" not in circuit.count_ops():
            if not equivalent(circuit, result):
                raise RuntimeError(f"Equivalence failed for {name}")
            print("  Full unitary verified")
        else:
            print("  Connectivity verified. Unitary check skipped.")


if __name__ == "__main__":
    main()
