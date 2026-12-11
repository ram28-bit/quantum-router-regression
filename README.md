# Hardware-aware quantum circuit routing

A physical CX requires a supported edge between its operands.  
This repository implements two Qiskit routing passes, `ShortestPath` and `LookAhead`, and benchmarks both against `SabreSwap`.  
Across 60 circuit–device pairs, `LookAhead` inserted **34.8% fewer SWAPs** than `ShortestPath` (6151 vs 9431). SABRE used 5870.

## 60-second quickstart

Run from the repository root with Python 3.11 on macOS or Linux. No IBM account is required.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m qroute --draw
python -m qroute example.qasm --device grid
```

The six-site demo expands five input CX gates to **32, 29 and 26 CX gates** for baseline, look-ahead and SABRE respectively. The CLI accepts OpenQASM 2 with single-qubit gates, CX, barriers and terminal measurements. Choose `small`, `line`, `grid` or `heavy_hex`.

### Python API

```python
from qiskit import QuantumCircuit
from qiskit.transpiler import CouplingMap, PassManager
from qroute.passes import LookAhead
qc = QuantumCircuit(5)
qc.h(0)
qc.cx(0, 4)
qc.cx(0, 1)
pm = PassManager([LookAhead(CouplingMap.from_line(5), window=8, horizon=2)])
print(pm.run(qc).draw("text"))
print([pm.property_set["final_layout"][q] for q in qc.qubits])
```

The last line gives the physical output site for each input wire. Both passes expect one full-width register named `q` on a connected, bidirectional map. For narrower inputs, `qroute.engine.route(qc, graph)` pads idle wires. Decompose gates wider than two qubits and unroll control flow first. The objective uses connectivity alone. It excludes calibration errors, gate durations and scheduling.

## Routing algorithm

Let $G=(V,E)$ have $n$ sites, maximum degree $Δ$ and hop distance $d$. The layout $π$ maps input wires bijectively to sites, including idle wires. Both [passes](qroute/passes.py) traverse the same topological order and start at identity.

1. **Select the active gate.** For operands at $a,b$, emit the gate if $d(a,b)=1$. Otherwise, `ShortestPath` moves $a$ to the lowest-index neighbor $x$ satisfying $d(x,b)=d(a,b)-1$.
2. **Project the layout.** `LookAhead` tracks the active pair and the next $k$ two-qubit interactions, with $k ≤ w$ and default window $w=8$. Its search key is $((a,b,u_1,v_1,…,u_k,v_k),r)$, where the entries are physical sites and $r$ is the remaining search depth. Repeated wires retain every occurrence.
3. **Branch from either endpoint.** Enumerate all distance-reducing moves from $a$, then from $b$, in ascending neighbor order within each group. Apply each candidate transposition to every occurrence of its sites. Stop a branch at adjacency or after $h=2$ moves by default. The horizon counts SWAPs for the active gate.
4. **Score leaves.** Minimize the weighted distance penalty below. Propagate the minimum leaf score up each branch and cache identical keys within the decision. Earlier interactions receive greater weight. The score estimates future work because one move can help several pairs.

$$
C(s)=\sum_{i=1}^{k}\frac{d(u_i,v_i)-1}{i}
$$

5. **Commit one SWAP.** Break ties by enumeration order, update $π$ and search again. Emit the active gate once adjacent. Only inserted SWAPs change the routing permutation. The pass composes its final permutation with any existing `final_layout`.

### Bounds and termination

For initial distance $D$, each committed move reduces the active distance by exactly one. Both passes therefore insert exactly $D-1$ SWAPs for that gate under its incoming layout. Their choices change the incoming layouts of later gates. Neither guarantees a globally minimal circuit.

- **Search time.** At most $2Δ$ children per node and effective horizon $H=\min(h,D-1)$ give $O((w+1)(2Δ)^H)$ worst-case time per decision, including tuple updates and neighbor scans. For $S$ inserted SWAPs, multiply the uniform bound with $H=h$ by $S$.
- **Search space.** Each key stores $2k+2$ sites and a depth. The per-decision cache uses at most $O((w+1)(2Δ)^H)$ space. The baseline scans one neighbor list in $O(Δ)$ time per move.
- **Shared storage.** The distance matrix occupies $O(n^2)$ space. The layout, adjacency lists and materialized traversal of $m$ operations bring auxiliary storage to $O(n^2+m)$ before search, excluding the output DAG.

## Benchmark results

Each row aggregates 20 circuits. SWAPs, compiled two-qubit gates and depth are **sums**. Routing time is the **median of 20 per-circuit medians**. Values match [summary.csv](results/summary.csv) at recorded precision.

| Device | Method | Added SWAPs | Compiled CX | Depth sum | Median ms |
|---|---|---:|---:|---:|---:|
| line | baseline | 4989 | 16042 | 12304 | 1.4128 |
| line | lookahead | 3365 | 11170 | 6592 | 4.3264 |
| line | sabre | 3143 | 10504 | 4863 | 0.506 |
| grid | baseline | 1793 | 6454 | 5088 | 0.875 |
| grid | lookahead | 1065 | 4270 | 2868 | 2.25 |
| grid | sabre | 1099 | 4372 | 2535 | 0.4995 |
| heavy_hex | baseline | 2649 | 9022 | 6629 | 1.0217 |
| heavy_hex | lookahead | 1721 | 6238 | 3578 | 2.4607 |
| heavy_hex | sabre | 1628 | 5959 | 3190 | 0.4916 |

### Where the heuristic wins and loses

Look-ahead used fewer SWAPs than baseline in all 60 cases. Against SABRE it won 25, tied 3 and lost 32. The [individual runs](results/runs.csv) isolate the following differences.

- **Grid Pareto tradeoff.** Look-ahead saved 34 SWAPs (102 CX) versus SABRE but added 333 units of summed depth. The QAOA rings account for 23 of those saved SWAPs. The score rewards proximity and gives no credit for parallel execution.
- **Line and heavy hex.** Matching circuits account for 171 of the 222 excess SWAPs on the line and 59 of 93 on heavy hex. On the line, random seed 23 cost 284 SWAPs versus SABRE’s 222. Fixed gate order and mandatory shortest-path progress restrict the search. SABRE can choose among dependency-ready gates. An ablation would be needed to separate these effects.
- **Runtime.** SABRE was fastest on all three maps. Look-ahead performs recursive tuple updates, hashing and scoring in Python. Qiskit runs SABRE’s routing kernel in Rust. The timings combine algorithm choice, implementation language and pass setup, so they cannot quantify Python overhead alone.

## Verification and reproduction

Run from the repository root. The benchmark overwrites the three files in `results/`. Preserve the original files before comparing machines.

```bash
python -m unittest discover -s tests -v
python -m qroute.benchmark
```

| Setting | Recorded configuration |
|---|---|
| Environment | Python 3.11.9, Qiskit 2.6.3, macOS 27.2.1 arm64. See [environment.json](results/environment.json). |
| Inputs | 18 logical qubits. For each seed, [cases.py](qroute/cases.py) uses one Python `Random` stream in order for random interactions, GHZ star, six matching layers and two QAOA rounds on a relabeled cycle. |
| Workload seeds | `11, 23, 37, 51, 73`. Generate all four families in sequence to preserve RNG state. |
| Coupling maps | `from_line(18)`, `from_grid(3, 6)`, `from_heavy_hex(3)`. Heavy hex has 19 sites with site 18 initially idle. |
| Placement and passes | Identity layout, one routing pass, no layout search or post-routing optimization. Look-ahead uses `window=8, horizon=2`. SABRE uses `heuristic="decay", seed=42, trials=1`. |
| Gate accounting | Inputs contain no SWAPs. Each inserted SWAP expands to three CX gates. Depth includes single-qubit gates after expansion. Output restoration is excluded. |
| Timing | One warm-up then five timed calls per case and method. `perf_counter_ns` covers pass construction and `PassManager.run` on a shared map. Padding, expansion and validation are excluded. Wall times vary by host and load. |

The [benchmark](qroute/benchmark.py) checks edge legality and the final permutation for every case. All five repeats must match the warm-up circuit and mapping. Each of the 180 large-run rows records the output mapping, five timing samples and circuit metrics.

**Exact verification passed for 180 small cases** across four families, five seeds, three routers and three six-site maps. These are a line, a 2 × 3 grid and a heavy-hex patch reduced in site order `[14, 1, 2, 10, 13, 16]`.

The [verifier](qroute/engine.py) undoes the output permutation on a copy and compares the complete operators up to global phase with `Operator.equiv`. Restoration SWAPs may be nonlocal and serve only this check. Dense operators require $O(4^n)$ memory, so the verifier caps inputs at eight physical qubits. The 18-qubit benchmarks have structural checks only.

## References

- [Qiskit SabreSwap API](https://quantum.cloud.ibm.com/docs/en/api/qiskit/qiskit.transpiler.passes.SabreSwap)
- [Li, Ding and Xie, Tackling the Qubit Mapping Problem for NISQ-Era Quantum Devices](https://arxiv.org/abs/1809.02573)
