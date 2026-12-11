"""Seeded, SWAP-free workloads. Each uses only single-qubit gates and CX."""
from random import Random

from qiskit import QuantumCircuit
from qiskit.transpiler import CouplingMap


def devices():
    return {"line": CouplingMap.from_line(18),
            "grid": CouplingMap.from_grid(3, 6),
            "heavy_hex": CouplingMap.from_heavy_hex(3)}


def workloads(n, seed):
    rng = Random(seed)
    order = list(range(n))
    rng.shuffle(order)

    random = QuantumCircuit(n)
    for _ in range(4 * n):
        a, b = rng.sample(range(n), 2)
        random.ry(rng.random(), a)
        random.cx(a, b)
    yield "random", random

    star = QuantumCircuit(n)
    star.h(order[0])
    for target in order[1:]:
        star.cx(order[0], target)
    yield "star", star

    layers = QuantumCircuit(n)
    for _ in range(6):
        rng.shuffle(order)
        for a, b in zip(order[::2], order[1::2]):
            layers.h(a)
            layers.cx(a, b)
    yield "matching", layers

    # Two rounds of MaxCut QAOA on a randomly relabeled cycle.
    ring = QuantumCircuit(n)
    ring.h(range(n))
    for gamma, beta in [(0.37, 0.21), (0.55, 0.42)]:
        for a, b in zip(order, order[1:] + order[:1]):
            ring.cx(a, b)
            ring.rz(2 * gamma, b)
            ring.cx(a, b)
        ring.rx(2 * beta, range(n))
    yield "qaoa_ring", ring
