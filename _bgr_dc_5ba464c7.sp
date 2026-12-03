.title BGR DC
.lib "/home/royalewithcheese/.ciel/sky130A/libs.tech/ngspice/sky130.lib.spice" tt
Vsup vin 0 DC 1.8
.subckt bgr vin vref na nb pg
Xp1 na pg vin vin sky130_fd_pr__pfet_01v8 L=10.0 W=100.0 nf=4
Xp2 nb pg vin vin sky130_fd_pr__pfet_01v8 L=10.0 W=100.0 nf=4
Xp3 vref pg vin vin sky130_fd_pr__pfet_01v8 L=10.0 W=100.0 nf=4
Xq1 0 0 na sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_1 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_2 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_3 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_4 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_5 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_6 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_7 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_8 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_9 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_10 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_11 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_12 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_13 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_14 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_15 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_16 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_17 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_18 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_19 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_20 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_21 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_22 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_23 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_24 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_25 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_26 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_27 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_28 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_29 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_30 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_31 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xq2_32 0 0 ne2 sky130_fd_pr__pnp_05v5_W3p40L3p40
Xa1 nd nb atail 0 sky130_fd_pr__nfet_01v8 L=8.0 W=100.0 nf=2
Xa2 pg na atail 0 sky130_fd_pr__nfet_01v8 L=8.0 W=100.0 nf=2
Xa3 nd nd vin vin sky130_fd_pr__pfet_01v8 L=8.0 W=100.0 nf=2
Xa4 pg nd vin vin sky130_fd_pr__pfet_01v8 L=8.0 W=100.0 nf=2
Xa5 atail nbias 0 0 sky130_fd_pr__nfet_01v8 L=8.0 W=100.0 nf=2
Xa6 nbias nbias 0 0 sky130_fd_pr__nfet_01v8 L=8.0 W=100.0 nf=2
Xsu1 su 0 vin vin sky130_fd_pr__pfet_01v8 L=8 W=0.42 nf=1
Xsu2 su na 0 0 sky130_fd_pr__nfet_01v8 L=0.15 W=20 nf=1
Xsu3 pg su 0 0 sky130_fd_pr__nfet_01v8 L=0.5 W=4 nf=1
R1 nb ne2 50000.0
R2a na 0 302000.0
R2b nb 0 302000.0
R3 vref 0 297600.0
Ibias vin nbias 2.8e-05
Cc pg 0 5e-11
Cref vref 0 1e-10
.ends bgr
XBGR vin vref na nb pg bgr

.temp -15
.control
set filetype=ascii
dc Vsup 1.7 1.9 0.1
set wr_singlescale
set wr_vecnames
wrdata _bgr_dc_5ba464c7.txt v(vref) i(Vsup) v(na) v(nb)
.endc
