"""Run with python -m qroute.benchmark."""
import csv
import json
import platform
from pathlib import Path
from statistics import median

import qiskit
from qiskit.transpiler import CouplingMap

from .cases import devices, workloads
from .engine import METHODS, equivalent, expand, route, validate

SEEDS = (11, 23, 37, 51, 73)
REPEATS = 5


def measure(source, graph, method):
    first = route(source, graph, method)  # untimed warm-up for the sample
    validate(first, graph)
    times = []
    for _ in range(REPEATS):
        run = route(source, graph, method)
        if run.mapping != first.mapping or run.circuit != first.circuit:
            raise RuntimeError("Fixed-seed run was not reproducible")
        times.append(run.milliseconds)
    compiled = expand(first.circuit)
    swaps = first.circuit.count_ops().get("swap", 0)
    count = compiled.num_nonlocal_gates()
    if count != source.num_nonlocal_gates() + 3 * swaps:
        raise ValueError("Unexpected decomposition")
    return dict(swaps=swaps, two_qubit=count, depth=compiled.depth(),
                compile_ms=round(median(times), 4), mapping=first.mapping,
                samples_ms=[round(t, 5) for t in times])


def verify_small():
    # Three arms around site 14 on the distance-3 heavy-hex graph.
    patch = CouplingMap.from_heavy_hex(3).reduce([14, 1, 2, 10, 13, 16])
    graphs = [CouplingMap.from_line(6), CouplingMap.from_grid(2, 3), patch]
    checked = 0
    for graph in graphs:
        for seed in SEEDS:
            for name, source in workloads(6, seed):
                for method in METHODS:
                    result = route(source, graph, method)
                    validate(result, graph)
                    if not equivalent(source, result):
                        raise RuntimeError((graph, seed, name, method))
                    checked += 1
    return checked


def write_table(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def main():
    folder = Path("results")
    folder.mkdir(exist_ok=True)
    checked = verify_small()
    print(f"{checked} exact comparisons passed")
    rows, summary = [], []
    for device, graph in devices().items():
        for seed in SEEDS:
            for name, source in workloads(18, seed):
                for method in METHODS:
                    rows.append(dict(device=device, case=name, seed=seed, method=method,
                                     input_cx=source.count_ops()["cx"],
                                     **measure(source, graph, method)))
        for method in METHODS:
            group = [r for r in rows if r["device"] == device and r["method"] == method]
            record = dict(device=device, method=method,
                          **{k: sum(r[k] for r in group) for k in ("swaps", "two_qubit", "depth")},
                          median_ms=round(median(r["compile_ms"] for r in group), 4))
            summary.append(record)
            print(record)
    write_table(folder / "runs.csv", rows)
    write_table(folder / "summary.csv", summary)
    environment = dict(qiskit=qiskit.__version__, python=platform.python_version(),
                       platform=platform.platform(), exact_checks=checked,
                       seeds=SEEDS, repeats=REPEATS, sabre_seed=42, trials=1)
    (folder / "environment.json").write_text(json.dumps(environment, indent=2) + "\n")


if __name__ == "__main__":
    main()
