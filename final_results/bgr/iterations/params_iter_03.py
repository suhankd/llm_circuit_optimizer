import core
globals().update(vars(core))

from dataclasses import dataclass

@dataclass
class BGRParams:

    W_mir: float = 53.0
    L_mir: float = 8.0

    W_in: float = 88.0
    L_in: float = 5.0

    W_load: float = 40.0
    L_load: float = 8.0

    W_tail: float = 38.0
    L_tail: float = 5.0

    Ibias: float = 5.0e-6

    R1: float = 5.9e3
    R2: float = 55.0e3
    R3: float = 54.0e3

    N_pnp: int = 8

    Cc: float = 12.0e-12
    Cref: float = 100.0e-12