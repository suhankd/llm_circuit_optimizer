.title Comparator optimised
.lib "/home/royalewithcheese/.ciel/sky130A/libs.tech/ngspice/sky130.lib.spice" tt
.subckt comparator vinp vinn clk vdd outp outn dp dn
Xclk tail clk 0 0 sky130_fd_pr__nfet_01v8 L=0.15 W=10.0 nf=2
X1 dp vinp tail 0 sky130_fd_pr__nfet_01v8 L=0.15 W=26.0 nf=2
X2 dn vinn tail 0 sky130_fd_pr__nfet_01v8 L=0.15 W=26.0 nf=2
X3 outn outp dp 0 sky130_fd_pr__nfet_01v8 L=0.15 W=6.0 nf=1
X4 outp outn dn 0 sky130_fd_pr__nfet_01v8 L=0.15 W=6.0 nf=1
X5 outn outp vdd vdd sky130_fd_pr__pfet_01v8 L=0.15 W=6.0 nf=1
X6 outp outn vdd vdd sky130_fd_pr__pfet_01v8 L=0.15 W=6.0 nf=1
X7 outn clk vdd vdd sky130_fd_pr__pfet_01v8 L=0.15 W=4.0 nf=1
X8 outp clk vdd vdd sky130_fd_pr__pfet_01v8 L=0.15 W=4.0 nf=1
X9 dp clk vdd vdd sky130_fd_pr__pfet_01v8 L=0.15 W=2.0 nf=1
X10 dn clk vdd vdd sky130_fd_pr__pfet_01v8 L=0.15 W=2.0 nf=1
Clp outp 0 6e-15
Cln outn 0 6e-15
.ends comparator

