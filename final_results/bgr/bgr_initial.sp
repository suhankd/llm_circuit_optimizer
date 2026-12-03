.title BGR initial
.lib "/home/royalewithcheese/.ciel/sky130A/libs.tech/ngspice/sky130.lib.spice" tt
.subckt bgr vin vref na nb pg
Xp1 na pg vin vin sky130_fd_pr__pfet_01v8 L=2.0 W=20.0 nf=4
Xp2 nb pg vin vin sky130_fd_pr__pfet_01v8 L=2.0 W=20.0 nf=4
Xp3 vref pg vin vin sky130_fd_pr__pfet_01v8 L=2.0 W=20.0 nf=4
Xq1 0 0 na sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_1 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_2 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_3 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_4 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_5 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_6 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_7 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_8 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xa1 nd nb atail 0 sky130_fd_pr__nfet_01v8 L=1.0 W=10.0 nf=2
Xa2 pg na atail 0 sky130_fd_pr__nfet_01v8 L=1.0 W=10.0 nf=2
Xa3 nd nd vin vin sky130_fd_pr__pfet_01v8 L=1.0 W=10.0 nf=2
Xa4 pg nd vin vin sky130_fd_pr__pfet_01v8 L=1.0 W=10.0 nf=2
Xa5 atail nbias 0 0 sky130_fd_pr__nfet_01v8 L=1.0 W=10.0 nf=2
Xa6 nbias nbias 0 0 sky130_fd_pr__nfet_01v8 L=1.0 W=10.0 nf=2
Xsu1 su 0 vin vin sky130_fd_pr__pfet_01v8 L=8 W=0.42 nf=1
Xsu2 su na 0 0 sky130_fd_pr__nfet_01v8 L=0.15 W=20 nf=1
Xsu3 pg su 0 0 sky130_fd_pr__nfet_01v8 L=0.5 W=4 nf=1
R1 nb ne2 5400.0
R2a na 0 51000.0
R2b nb 0 51000.0
R3 vref 0 49000.0
Ibias vin nbias 5e-06
Cc pg 0 2e-12
Cref vref 0 5e-12
.ends bgr

