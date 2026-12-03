import core
globals().update(vars(core))

from dataclasses import dataclass

@dataclass
class LDOParams:

    W_pass: float = 100.0
    L_pass: float = 0.15
    nf_pass: int = 20
    M_pass: int = 20

    W_in: float = 100.0
    L_in: float = 4.0

    W_mir: float = 100.0
    L_mir: float = 4.0

    W_tail: float = 100.0
    L_tail: float = 4.0

    W_bias: float = 20.0
    L_bias: float = 4.0

    Ibias: float = 36.0e-6

    Rfb_top: float = 248.0e3
    Rfb_bot: float = 250.0e3

    Rc: float = 300.0e3
    Cc: float = 50.0e-12

    Cout: float = 1.0e-6