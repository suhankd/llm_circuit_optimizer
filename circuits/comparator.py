import core
globals().update(vars(core))

# StrongARM dynamic comparator.
#
# clk low  : precharge PMOS pull outp, outn, dp and dn to vdd
# clk high : tail turns on, dp/dn discharge at a rate set by the input
#            pair, then the back-to-back latch regenerates
#
# Polarity: vinp > vinn discharges dp faster, which pulls outn low
# through the cross-coupled NMOS, so outp settles high.
#
# dp and dn are brought out so the noise testbench can look at the
# integrating nodes with the latch broken.

class comparator(SubCircuitFactory):

    NAME = 'comparator'

    NODES = (
        'vinp',
        'vinn',
        'clk',
        'vdd',
        'outp',
        'outn',
        'dp',
        'dn'
    )

    def __init__(
        self,
        W_clk=10,
        L_clk=0.15,
        W_in=8,
        L_in=0.15,
        W_nl=4,
        L_nl=0.15,
        W_pl=4,
        L_pl=0.15,
        W_pre=2,
        L_pre=0.15,
        W_prex=1,
        Cload=5e-15
    ):

        super().__init__()

        # -----------------------------------------------------
        # CLOCKED TAIL
        # -----------------------------------------------------

        self.raw_spice += nfet(
            'clk',
            'tail',
            'clk',
            self.gnd,
            self.gnd,
            W=W_clk,
            L=L_clk,
            nf=2
        )

        # -----------------------------------------------------
        # INPUT PAIR
        # -----------------------------------------------------

        self.raw_spice += nfet(
            '1',
            'dp',
            'vinp',
            'tail',
            self.gnd,
            W=W_in,
            L=L_in,
            nf=2
        )

        self.raw_spice += nfet(
            '2',
            'dn',
            'vinn',
            'tail',
            self.gnd,
            W=W_in,
            L=L_in,
            nf=2
        )

        # -----------------------------------------------------
        # NMOS REGENERATIVE PAIR
        # -----------------------------------------------------

        self.raw_spice += nfet(
            '3',
            'outn',
            'outp',
            'dp',
            self.gnd,
            W=W_nl,
            L=L_nl,
            nf=1
        )

        self.raw_spice += nfet(
            '4',
            'outp',
            'outn',
            'dn',
            self.gnd,
            W=W_nl,
            L=L_nl,
            nf=1
        )

        # -----------------------------------------------------
        # PMOS REGENERATIVE PAIR
        # -----------------------------------------------------

        self.raw_spice += pfet(
            '5',
            'outn',
            'outp',
            'vdd',
            'vdd',
            W=W_pl,
            L=L_pl,
            nf=1
        )

        self.raw_spice += pfet(
            '6',
            'outp',
            'outn',
            'vdd',
            'vdd',
            W=W_pl,
            L=L_pl,
            nf=1
        )

        # -----------------------------------------------------
        # RESET / PRECHARGE STAGE
        # -----------------------------------------------------

        self.raw_spice += pfet(
            '7',
            'outn',
            'clk',
            'vdd',
            'vdd',
            W=W_pre,
            L=L_pre,
            nf=1
        )

        self.raw_spice += pfet(
            '8',
            'outp',
            'clk',
            'vdd',
            'vdd',
            W=W_pre,
            L=L_pre,
            nf=1
        )

        self.raw_spice += pfet(
            '9',
            'dp',
            'clk',
            'vdd',
            'vdd',
            W=W_prex,
            L=L_pre,
            nf=1
        )

        self.raw_spice += pfet(
            '10',
            'dn',
            'clk',
            'vdd',
            'vdd',
            W=W_prex,
            L=L_pre,
            nf=1
        )

        # -----------------------------------------------------
        # OUTPUT LOADING (following latch)
        # -----------------------------------------------------

        self.C(
            'lp',
            'outp',
            self.gnd,
            Cload
        )

        self.C(
            'ln',
            'outn',
            self.gnd,
            Cload
        )
