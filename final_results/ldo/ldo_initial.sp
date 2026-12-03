.title LDO initial
.lib "/home/royalewithcheese/.ciel/sky130A/libs.tech/ngspice/sky130.lib.spice" tt
.subckt ldo vin vout vref fb_amp fb_div eao
Xb1 pbias pbias vin vin sky130_fd_pr__pfet_01v8 L=0.5 W=10.0 nf=2
Xtail tail pbias vin vin sky130_fd_pr__pfet_01v8 L=0.5 W=40.0 nf=8
X1 n1 fb_amp tail vin sky130_fd_pr__pfet_01v8 L=0.5 W=20.0 nf=4
X2 eao vref tail vin sky130_fd_pr__pfet_01v8 L=0.5 W=20.0 nf=4
X3 n1 n1 0 0 sky130_fd_pr__nfet_01v8 L=0.5 W=10.0 nf=2
X4 eao n1 0 0 sky130_fd_pr__nfet_01v8 L=0.5 W=10.0 nf=2
Xpass1 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass2 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass3 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass4 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass5 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass6 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass7 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass8 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass9 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass10 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass11 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass12 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass13 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass14 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass15 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass16 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass17 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass18 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass19 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass20 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass21 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass22 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass23 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass24 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass25 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass26 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass27 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass28 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass29 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass30 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass31 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass32 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass33 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass34 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass35 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass36 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass37 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass38 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass39 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Xpass40 vout eao vin vin sky130_fd_pr__pfet_01v8 L=0.15 W=100.0 nf=20
Ibias pbias 0 1e-05
Rc eao nc 20000.0
Cc nc vout 2e-12
Rfbt vout fb_div 500000.0
Rfbb fb_div 0 500000.0
Cout vout 0 1e-10
.ends ldo

