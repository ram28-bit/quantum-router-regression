OPENQASM 2.0;
include "qelib1.inc";
qreg q[5];
h q[0];
cx q[0],q[4];
rz(0.3) q[4];
cx q[1],q[4];
cx q[0],q[2];
