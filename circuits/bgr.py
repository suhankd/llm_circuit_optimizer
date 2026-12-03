import core
globals().update(vars(core))

# Current-mode (Banba) bandgap reference.

class bgr(SubCircuitFactory):

    NAME = 'bgr'

    NODES = ('vin', 'vref', 'na', 'nb', 'pg')

    def __init__(
        self,
        W_mir=20,
        L_mir=2,
        W_in=10,
        L_in=1,
        W_load=10,
        L_load=1,
        W_tail=10,
        L_tail=1,
        Ibias=5e-6,
        R1=5.4e3,
        R2=51e3,
        R3=49e3,
        N_pnp=8,
        Cc=2e-12,
        Cref=5e-12
    ):

        super().__init__()

        # PMOS MIRROR (three equal branches)

        self.raw_spice += pfet(
            'p1',
            'na',
            'pg',
            'vin',
            'vin',
            W=W_mir,
            L=L_mir,
            nf=4
        )

        self.raw_spice += pfet(
            'p2',
            'nb',
            'pg',
            'vin',
            'vin',
            W=W_mir,
            L=L_mir,
            nf=4
        )

        self.raw_spice += pfet(
            'p3',
            'vref',
            'pg',
            'vin',
            'vin',
            W=W_mir,
            L=L_mir,
            nf=4
        )

        # PNP CORE Q1 single, Q2 N_pnp-times larger -> dVbe = VT*ln(N)
        # across R1.

        self.raw_spice += pnp(
            'q1',
            self.gnd,
            self.gnd,
            'na'
        )

        self.R(
            '1',
            'nb',
            'ne2',
            R1
        )

        # N_pnp parallel devices give the emitter-area ratio, and
        # therefore dVbe = VT * ln(N_pnp) across R1.

        for i in range(int(N_pnp)):

            self.raw_spice += pnp(
                f'q2_{i + 1}',
                self.gnd,
                self.gnd,
                'ne2'
            )

        # CTAT RESISTORS AND OUTPUT RESISTOR

        self.R(
            '2a',
            'na',
            self.gnd,
            R2
        )

        self.R(
            '2b',
            'nb',
            self.gnd,
            R2
        )

        self.R(
            '3',
            'vref',
            self.gnd,
            R3
        )

        # ERROR AMPLIFIER NMOS input pair, PMOS mirror load, output = pg.

        self.raw_spice += nfet(
            'a1',
            'nd',
            'nb',
            'atail',
            self.gnd,
            W=W_in,
            L=L_in,
            nf=2
        )

        self.raw_spice += nfet(
            'a2',
            'pg',
            'na',
            'atail',
            self.gnd,
            W=W_in,
            L=L_in,
            nf=2
        )

        self.raw_spice += pfet(
            'a3',
            'nd',
            'nd',
            'vin',
            'vin',
            W=W_load,
            L=L_load,
            nf=2
        )

        self.raw_spice += pfet(
            'a4',
            'pg',
            'nd',
            'vin',
            'vin',
            W=W_load,
            L=L_load,
            nf=2
        )

        self.raw_spice += nfet(
            'a5',
            'atail',
            'nbias',
            self.gnd,
            self.gnd,
            W=W_tail,
            L=L_tail,
            nf=2
        )

        self.raw_spice += nfet(
            'a6',
            'nbias',
            'nbias',
            self.gnd,
            self.gnd,
            W=W_tail,
            L=L_tail,
            nf=2
        )

        self.I(
            'bias',
            'vin',
            'nbias',
            Ibias
        )

        # COMPENSATION

        self.C(
            'c',
            'pg',
            self.gnd,
            Cc
        )

        self.C(
            'ref',
            'vref',
            self.gnd,
            Cref
        )

        # STARTUP CIRCUIT (fixed sizes) na = 0 at power-up -> su is pulled
        # high -> pg is pulled down -> the mirror conducts.

        self.raw_spice += pfet(
            'su1',
            'su',
            self.gnd,
            'vin',
            'vin',
            W=0.42,
            L=8,
            nf=1
        )

        self.raw_spice += nfet(
            'su2',
            'su',
            'na',
            self.gnd,
            self.gnd,
            W=20,
            L=0.15,
            nf=1
        )

        self.raw_spice += nfet(
            'su3',
            'pg',
            'su',
            self.gnd,
            self.gnd,
            W=4,
            L=0.5,
            nf=1
        )
