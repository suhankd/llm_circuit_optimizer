import core
globals().update(vars(core))

from dataclasses import dataclass

@dataclass
class BGRParams:

    W_mir: float = 20.0
    L_mir: float = 2.0

    W_in: float = 10.0
    L_in: float = 1.0

    W_load: float = 10.0
    L_load: float = 1.0

    W_tail: float = 10.0
    L_tail: float = 1.0

    Ibias: float = 5.0e-6

    R1: float = 5.4e3
    R2: float = 51.0e3
    R3: float = 49.0e3

    N_pnp: int = 8

    Cc: float = 2.0e-12
    Cref: float = 5.0e-12
