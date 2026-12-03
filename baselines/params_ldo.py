import core
globals().update(vars(core))

from dataclasses import dataclass

@dataclass
class LDOParams:

    W_pass: float = 100.0
    L_pass: float = 0.15
    nf_pass: int = 20
    M_pass: int = 40

    W_in: float = 20.0
    L_in: float = 0.5

    W_mir: float = 10.0
    L_mir: float = 0.5

    W_tail: float = 40.0
    L_tail: float = 0.5

    W_bias: float = 10.0
    L_bias: float = 0.5

    Ibias: float = 10.0e-6

    Rfb_top: float = 500e3
    Rfb_bot: float = 500e3

    Rc: float = 20e3
    Cc: float = 2.0e-12

    Cout: float = 100e-12
