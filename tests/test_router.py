import unittest

from qiskit import QuantumCircuit
from qiskit.transpiler import CouplingMap, PassManager, TranspilerError

from qroute.benchmark import verify_small
from qroute.engine import METHODS, equivalent, expand, route, validate
from qroute.passes import LookAhead, ShortestPath


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.line = CouplingMap.from_line(5)

    def test_suite(self):
        self.assertEqual(verify_small(), 180)

    def test_known_path(self):
        q = QuantumCircuit(5)
        q.cx(0, 4)
        for method in METHODS:
            r = route(q, self.line, method)
            self.assertEqual(r.circuit.count_ops()["swap"], 3)
            self.assertEqual(expand(r.circuit).count_ops()["cx"], 10)
            self.assertTrue(equivalent(q, r))

    def test_wrong_mapping_detected(self):
        q = QuantumCircuit(5)
        q.cx(0, 4)
        r = route(q, self.line, "baseline")
        self.assertEqual(r.mapping, [3, 0, 1, 2, 4])
        r.mapping = list(range(5))
        self.assertFalse(equivalent(q, r))

    def test_padding_phase_and_logical_swap(self):
        q = QuantumCircuit(4, global_phase=0.2)
        q.ry(0.5, 1)
        q.swap(0, 3)
        q.barrier()
        q.cx(1, 3)
        for method in METHODS:
            r = route(q, self.line, method)
            validate(r, self.line)
            self.assertTrue(equivalent(q, r))

    def test_empty_and_local(self):
        q = QuantumCircuit(5)
        for method in METHODS:
            self.assertTrue(equivalent(q, route(q, self.line, method)))
        q.cx(2, 1)
        for method in METHODS:
            self.assertNotIn("swap", route(q, self.line, method).circuit.count_ops())

    def test_measurement_follows_logical_wire(self):
        q = QuantumCircuit(5, 1)
        q.cx(0, 4)
        q.measure(0, 0)
        r = route(q, self.line, "baseline")
        measure = r.circuit.data[-1]
        self.assertEqual(r.circuit.find_bit(measure.qubits[0]).index, r.mapping[0])
        self.assertEqual(r.circuit.find_bit(measure.clbits[0]).index, 0)

    def test_invalid_inputs(self):
        with self.assertRaises(TranspilerError):
            LookAhead(CouplingMap([[0, 1]]))
        with self.assertRaises(TranspilerError):
            ShortestPath(CouplingMap([[0, 1], [1, 0], [2, 3], [3, 2]]))
        with self.assertRaises(ValueError):
            LookAhead(self.line, horizon=0)
        with self.assertRaises(ValueError):
            route(QuantumCircuit(6), self.line)
        with self.assertRaises(TranspilerError):
            PassManager([LookAhead(self.line)]).run(QuantumCircuit(4))
        q = QuantumCircuit(5)
        q.ccx(0, 1, 2)
        with self.assertRaises(TranspilerError):
            route(q, self.line)


if __name__ == "__main__":
    unittest.main()
