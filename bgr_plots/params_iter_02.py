import core
globals().update(vars(core))

from dataclasses import dataclass

@dataclass
class BGRParams:

    W_mir: float = 40.0
    L_mir: float = 6.0

    W_in: float = 70.0
    L_in: float = 4.0

    W_load: float = 30.0
    L_load: float = 6.0

    W_tail: float = 30.0
    L_tail: float = 4.0

    Ibias: float = 5.0e-6

    R1: float = 5.4e3
    R2: float = 55.0e3
    R3: float = 52.5e3

    N_pnp: int = 8

    Cc: float = 12.0e-12
    Cref: float = 90.0e-12