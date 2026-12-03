import core
globals().update(vars(core))

from dataclasses import dataclass

@dataclass
class ROParams:

    Wn: float = 1.0
    Wp: float = 2.0
    L: float = 0.4

    Cload: float = 1.0e-15
