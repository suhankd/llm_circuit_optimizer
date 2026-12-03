.title Ring Oscillator
.lib "/home/royalewithcheese/.ciel/sky130A/libs.tech/ngspice/sky130.lib.spice" tt
Vsup vdd 0 DC 1.2
.subckt ring_oscillator vdd out1 out2 out3 out4 out5
Xp1 out1 out5 vdd vdd sky130_fd_pr__pfet_01v8 L=0.30088 W=0.42 nf=1
Xn1 out1 out5 0 0 sky130_fd_pr__nfet_01v8 L=0.30088 W=0.42 nf=1
Xp2 out2 out1 vdd vdd sky130_fd_pr__pfet_01v8 L=0.30088 W=0.42 nf=1
Xn2 out2 out1 0 0 sky130_fd_pr__nfet_01v8 L=0.30088 W=0.42 nf=1
Xp3 out3 out2 vdd vdd sky130_fd_pr__pfet_01v8 L=0.30088 W=0.42 nf=1
Xn3 out3 out2 0 0 sky130_fd_pr__nfet_01v8 L=0.30088 W=0.42 nf=1
Xp4 out4 out3 vdd vdd sky130_fd_pr__pfet_01v8 L=0.30088 W=0.42 nf=1
Xn4 out4 out3 0 0 sky130_fd_pr__nfet_01v8 L=0.30088 W=0.42 nf=1
Xp5 out5 out4 vdd vdd sky130_fd_pr__pfet_01v8 L=0.30088 W=0.42 nf=1
Xn5 out5 out4 0 0 sky130_fd_pr__nfet_01v8 L=0.30088 W=0.42 nf=1
Cl1 out1 0 0.0
Cl2 out2 0 0.0
Cl3 out3 0 0.0
Cl4 out4 0 0.0
Cl5 out5 0 0.0
.ends ring_oscillator
XRO vdd out1 out2 out3 out4 out5 ring_oscillator

.temp 27
.ic v(out1)=0
.control
set filetype=ascii
tran 2.000000000e-12 6.000000000e-08
set wr_singlescale
set wr_vecnames
wrdata _ro_tran_3b3f7ffb.txt v(out5) v(out1) i(Vsup)
.endc
