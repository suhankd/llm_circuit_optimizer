.title OTA optimised
.lib "/home/royalewithcheese/.ciel/sky130A/libs.tech/ngspice/sky130.lib.spice" tt
.subckt ota vinp vinn vout vdd n1
Xb1 nbias nbias 0 0 sky130_fd_pr__nfet_01v8 L=1.0 W=100.0 nf=2
Xtail tail nbias 0 0 sky130_fd_pr__nfet_01v8 L=0.5 W=100.0 nf=8
X1 nd vinn tail 0 sky130_fd_pr__nfet_01v8 L=1.0 W=100.0 nf=4
X2 n1 vinp tail 0 sky130_fd_pr__nfet_01v8 L=1.0 W=100.0 nf=4
X3 nd nd vdd vdd sky130_fd_pr__pfet_01v8 L=1.5 W=60.0 nf=2
X4 n1 nd vdd vdd sky130_fd_pr__pfet_01v8 L=1.5 W=60.0 nf=2
X6 vout n1 vdd vdd sky130_fd_pr__pfet_01v8 L=0.6 W=100.0 nf=8
X7 vout nbias 0 0 sky130_fd_pr__nfet_01v8 L=0.4 W=100.0 nf=16
Ibias vdd nbias 3e-05
Rz n1 nz 800.0
Cc nz vout 3e-12
.ends ota

