import core
globals().update(vars(core))

from dataclasses import dataclass

@dataclass
class LDOParams:

    W_pass: float = 100.0
    L_pass: float = 0.18
    nf_pass: int = 20
    M_pass: int = 44

    W_in: float = 40.0
    L_in: float = 2.0

    W_mir: float = 30.0
    L_mir: float = 1.6

    W_tail: float = 60.0
    L_tail: float = 1.4

    W_bias: float = 20.0
    L_bias: float = 1.0

    Ibias: float = 20.0e-6

    Rfb_top: float = 25e3
    Rfb_bot: float = 25e3

    Rc: float = 200e3
    Cc: float = 18.0e-12

    Cout: float = 33.0e-9