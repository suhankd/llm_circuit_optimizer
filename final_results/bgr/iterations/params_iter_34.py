import core
globals().update(vars(core))

from dataclasses import dataclass

@dataclass
class BGRParams:

    W_mir: float = 100.0
    L_mir: float = 10.0

    W_in: float = 100.0
    L_in: float = 8.0

    W_load: float = 100.0
    L_load: float = 8.0

    W_tail: float = 100.0
    L_tail: float = 8.0

    Ibias: float = 30.0e-6

    R1: float = 47.5e3
    R2: float = 500.0e3
    R3: float = 488.4e3

    N_pnp: int = 8

    Cc: float = 50.0e-12
    Cref: float = 100.0e-12