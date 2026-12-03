.title Ring oscillator initial
.lib "/home/royalewithcheese/.ciel/sky130A/libs.tech/ngspice/sky130.lib.spice" tt
.subckt ring_oscillator vdd out1 out2 out3 out4 out5
Xp1 out1 out5 vdd vdd sky130_fd_pr__pfet_01v8 L=0.4 W=2.0 nf=1
Xn1 out1 out5 0 0 sky130_fd_pr__nfet_01v8 L=0.4 W=1.0 nf=1
Xp2 out2 out1 vdd vdd sky130_fd_pr__pfet_01v8 L=0.4 W=2.0 nf=1
Xn2 out2 out1 0 0 sky130_fd_pr__nfet_01v8 L=0.4 W=1.0 nf=1
Xp3 out3 out2 vdd vdd sky130_fd_pr__pfet_01v8 L=0.4 W=2.0 nf=1
Xn3 out3 out2 0 0 sky130_fd_pr__nfet_01v8 L=0.4 W=1.0 nf=1
Xp4 out4 out3 vdd vdd sky130_fd_pr__pfet_01v8 L=0.4 W=2.0 nf=1
Xn4 out4 out3 0 0 sky130_fd_pr__nfet_01v8 L=0.4 W=1.0 nf=1
Xp5 out5 out4 vdd vdd sky130_fd_pr__pfet_01v8 L=0.4 W=2.0 nf=1
Xn5 out5 out4 0 0 sky130_fd_pr__nfet_01v8 L=0.4 W=1.0 nf=1
Cl1 out1 0 1e-15
Cl2 out2 0 1e-15
Cl3 out3 0 1e-15
Cl4 out4 0 1e-15
Cl5 out5 0 1e-15
.ends ring_oscillator

