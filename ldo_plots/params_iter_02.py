import core
globals().update(vars(core))

from dataclasses import dataclass

@dataclass
class LDOParams:

    W_pass: float = 100.0
    L_pass: float = 0.15
    nf_pass: int = 20
    M_pass: int = 40

    W_in: float = 40.0
    L_in: float = 1.0

    W_mir: float = 30.0
    L_mir: float = 1.0

    W_tail: float = 60.0
    L_tail: float = 1.0

    W_bias: float = 20.0
    L_bias: float = 1.0

    Ibias: float = 12.0e-6

    Rfb_top: float = 500e3
    Rfb_bot: float = 500e3

    Rc: float = 30e3
    Cc: float = 5.0e-12

    Cout: float = 300e-12