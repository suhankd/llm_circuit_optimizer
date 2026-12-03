import core
globals().update(vars(core))

from dataclasses import dataclass

@dataclass
class OTAParams:

    W_in: float = 20.0
    L_in: float = 1.0

    W_mir: float = 10.0
    L_mir: float = 1.0

    W_tail: float = 40.0
    L_tail: float = 1.0

    W_bias: float = 10.0
    L_bias: float = 1.0

    W_2nd: float = 40.0
    L_2nd: float = 0.5

    W_cs: float = 80.0
    L_cs: float = 1.0

    Ibias: float = 10.0e-6

    Cc: float = 1.0e-12
    Rz: float = 2.0e3
