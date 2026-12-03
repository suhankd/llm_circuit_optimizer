import core
globals().update(vars(core))

from dataclasses import dataclass

@dataclass
class OTAParams:

    W_in: float = 100.0
    L_in: float = 1.0

    W_mir: float = 60.0
    L_mir: float = 1.5

    W_tail: float = 100.0
    L_tail: float = 0.5

    W_bias: float = 100.0
    L_bias: float = 1.0

    W_2nd: float = 100.0
    L_2nd: float = 0.6

    W_cs: float = 100.0
    L_cs: float = 0.4

    Ibias: float = 30.0e-6

    Cc: float = 3.0e-12
    Rz: float = 800.0