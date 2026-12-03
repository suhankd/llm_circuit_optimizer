import core
globals().update(vars(core))

# PMOS-pass LDO.
#
# Error amp is a PMOS input pair with an NMOS mirror load, so its output
# node can swing low enough to turn the pass device fully on.
#
# fb_amp is the diode-side input and vref the mirror-output-side input;
# that is the polarity which makes the overall loop negative.
#
# fb_amp and fb_div are brought out separately so the loop can be broken
# for the AC phase-margin testbench. Shorting them at the X instance
# closes the loop for DC / transient testbenches.

class ldo(SubCircuitFactory):

    NAME = 'ldo'

    NODES = (
        'vin',
        'vout',
        'vref',
        'fb_amp',
        'fb_div',
        'eao'
    )

    def __init__(
        self,
        W_pass=100,
        L_pass=0.15,
        nf_pass=20,
        M_pass=40,
        W_in=20,
        L_in=0.5,
        W_mir=10,
        L_mir=0.5,
        W_tail=40,
        L_tail=0.5,
        W_bias=10,
        L_bias=0.5,
        Ibias=10e-6,
        Rfb_top=500e3,
        Rfb_bot=500e3,
        Rc=20e3,
        Cc=2e-12,
        Cout=100e-12
    ):

        super().__init__()

        # -----------------------------------------------------
        # BIAS MIRROR
        # -----------------------------------------------------

        self.raw_spice += pfet(
            'b1',
            'pbias',
            'pbias',
            'vin',
            'vin',
            W=W_bias,
            L=L_bias,
            nf=2
        )

        self.I(
            'bias',
            'pbias',
            self.gnd,
            Ibias
        )

        # -----------------------------------------------------
        # ERROR AMPLIFIER TAIL
        # -----------------------------------------------------

        self.raw_spice += pfet(
            'tail',
            'tail',
            'pbias',
            'vin',
            'vin',
            W=W_tail,
            L=L_tail,
            nf=8
        )

        # -----------------------------------------------------
        # ERROR AMPLIFIER INPUT PAIR
        # -----------------------------------------------------

        self.raw_spice += pfet(
            '1',
            'n1',
            'fb_amp',
            'tail',
            'vin',
            W=W_in,
            L=L_in,
            nf=4
        )

        self.raw_spice += pfet(
            '2',
            'eao',
            'vref',
            'tail',
            'vin',
            W=W_in,
            L=L_in,
            nf=4
        )

        # -----------------------------------------------------
        # NMOS MIRROR LOAD
        # -----------------------------------------------------

        self.raw_spice += nfet(
            '3',
            'n1',
            'n1',
            self.gnd,
            self.gnd,
            W=W_mir,
            L=L_mir,
            nf=2
        )

        self.raw_spice += nfet(
            '4',
            'eao',
            'n1',
            self.gnd,
            self.gnd,
            W=W_mir,
            L=L_mir,
            nf=2
        )

        # -----------------------------------------------------
        # PASS DEVICE
        #
        # Model bins cap one instance near 100 um of total
        # width, so the millimetre-scale pass device is built
        # from M_pass parallel copies. They are emitted as
        # separate instances rather than with m= on one X line:
        # the sky130 subcircuit's own mult parameter does not
        # scale geometry, so a multiplier that ngspice chose to
        # ignore would silently leave the pass device tens of
        # times too small.
        # -----------------------------------------------------

        for i in range(int(M_pass)):

            self.raw_spice += pfet(
                f'pass{i + 1}',
                'vout',
                'eao',
                'vin',
                'vin',
                W=W_pass,
                L=L_pass,
                nf=nf_pass
            )

        # -----------------------------------------------------
        # MILLER COMPENSATION
        #
        # Series R-C from the pass gate to the output adds a
        # left-half-plane zero ahead of the gate pole.
        # -----------------------------------------------------

        self.R(
            'c',
            'eao',
            'nc',
            Rc
        )

        self.C(
            'c',
            'nc',
            'vout',
            Cc
        )

        # -----------------------------------------------------
        # FEEDBACK DIVIDER
        #
        # vout = vref * (Rfb_top + Rfb_bot) / Rfb_bot
        # -----------------------------------------------------

        self.R(
            'fbt',
            'vout',
            'fb_div',
            Rfb_top
        )

        self.R(
            'fbb',
            'fb_div',
            self.gnd,
            Rfb_bot
        )

        # -----------------------------------------------------
        # OUTPUT CAPACITOR
        # -----------------------------------------------------

        self.C(
            'out',
            'vout',
            self.gnd,
            Cout
        )
