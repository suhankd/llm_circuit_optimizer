import core
globals().update(vars(core))

# Five-stage CMOS ring oscillator.
#
# A minimum-size sky130 inverter ring runs far above 500 MHz, so the
# stage load capacitance Cload is an explicit design variable: the
# optimiser trades Cload against Wn/Wp/L to land on the target
# frequency at the lowest power.
#
# Every stage output out1..out5 is brought out so the transient
# testbench can pick a tap and measure per-stage delay.

class ring_oscillator(SubCircuitFactory):

    NAME = 'ring_oscillator'

    NODES = (
        'vdd',
        'out1',
        'out2',
        'out3',
        'out4',
        'out5'
    )

    def __init__(
        self,
        Wn=1,
        Wp=2,
        L=0.5,
        n_stages=5,
        Cload=40e-15
    ):

        super().__init__()

        for i in range(1, n_stages + 1):

            node_in = f'out{i - 1}' if i > 1 else f'out{n_stages}'
            node_out = f'out{i}'

            self.raw_spice += pfet(
                f'p{i}',
                node_out,
                node_in,
                'vdd',
                'vdd',
                W=Wp,
                L=L,
                nf=1
            )

            self.raw_spice += nfet(
                f'n{i}',
                node_out,
                node_in,
                self.gnd,
                self.gnd,
                W=Wn,
                L=L,
                nf=1
            )

            self.C(
                f'l{i}',
                node_out,
                self.gnd,
                Cload
            )
