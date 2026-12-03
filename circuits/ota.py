import core
globals().update(vars(core))

# Two-stage Miller-compensated OTA.
#
# Stage 1 : NMOS input pair, PMOS mirror load
# Stage 2 : PMOS common source with an NMOS current-sink load
# Comp    : Rz + Cc nulling-resistor Miller branch from n1 to vout
#
# The input pair is NMOS because |Vth| of the sky130 pfet is around
# 0.8 V: a PMOS pair at a 0.9 V common mode would need its tail node
# near 1.7 V, which leaves the tail device in triode on a 1.8 V supply
# and collapses gm. An NMOS pair at Vgs = 0.9 V sits comfortably.
#
# vinp is the non-inverting input and vinn the inverting input, so
# wiring vout back to vinn is negative feedback (used by the unity-gain
# and the DC-feedback AC testbenches).
#
# n1 (first-stage output) is brought out for observability.

class ota(SubCircuitFactory):

    NAME = 'ota'

    NODES = (
        'vinp',
        'vinn',
        'vout',
        'vdd',
        'n1'
    )

    def __init__(
        self,
        W_in=20,
        L_in=1,
        W_mir=10,
        L_mir=1,
        W_tail=40,
        L_tail=1,
        W_bias=10,
        L_bias=1,
        W_2nd=40,
        L_2nd=0.5,
        W_cs=80,
        L_cs=1,
        Ibias=10e-6,
        Cc=1e-12,
        Rz=2e3
    ):

        super().__init__()

        # -----------------------------------------------------
        # BIAS MIRROR
        # -----------------------------------------------------

        self.raw_spice += nfet(
            'b1',
            'nbias',
            'nbias',
            self.gnd,
            self.gnd,
            W=W_bias,
            L=L_bias,
            nf=2
        )

        self.I(
            'bias',
            'vdd',
            'nbias',
            Ibias
        )

        # -----------------------------------------------------
        # STAGE 1 TAIL
        # -----------------------------------------------------

        self.raw_spice += nfet(
            'tail',
            'tail',
            'nbias',
            self.gnd,
            self.gnd,
            W=W_tail,
            L=L_tail,
            nf=8
        )

        # -----------------------------------------------------
        # STAGE 1 INPUT PAIR
        #
        # vinn -> diode side (nd), vinp -> output side (n1)
        # -----------------------------------------------------

        self.raw_spice += nfet(
            '1',
            'nd',
            'vinn',
            'tail',
            self.gnd,
            W=W_in,
            L=L_in,
            nf=4
        )

        self.raw_spice += nfet(
            '2',
            'n1',
            'vinp',
            'tail',
            self.gnd,
            W=W_in,
            L=L_in,
            nf=4
        )

        # -----------------------------------------------------
        # STAGE 1 PMOS MIRROR LOAD
        # -----------------------------------------------------

        self.raw_spice += pfet(
            '3',
            'nd',
            'nd',
            'vdd',
            'vdd',
            W=W_mir,
            L=L_mir,
            nf=2
        )

        self.raw_spice += pfet(
            '4',
            'n1',
            'nd',
            'vdd',
            'vdd',
            W=W_mir,
            L=L_mir,
            nf=2
        )

        # -----------------------------------------------------
        # STAGE 2
        #
        # PMOS common source driven by n1, NMOS current sink load
        # -----------------------------------------------------

        self.raw_spice += pfet(
            '6',
            'vout',
            'n1',
            'vdd',
            'vdd',
            W=W_2nd,
            L=L_2nd,
            nf=8
        )

        self.raw_spice += nfet(
            '7',
            'vout',
            'nbias',
            self.gnd,
            self.gnd,
            W=W_cs,
            L=L_cs,
            nf=16
        )

        # -----------------------------------------------------
        # MILLER COMPENSATION
        # -----------------------------------------------------

        self.R(
            'z',
            'n1',
            'nz',
            Rz
        )

        self.C(
            'c',
            'nz',
            'vout',
            Cc
        )
