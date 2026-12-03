import core
globals().update(vars(core))

from dataclasses import dataclass

@dataclass
class ROParams:

    Wn: float = 0.8
    Wp: float = 1.6
    L: float = 0.28

    Cload: float = 0.0