import core
globals().update(vars(core))

from dataclasses import dataclass

@dataclass
class ROParams:

    Wn: float = 0.42
    Wp: float = 0.84
    L: float = 0.30168

    Cload: float = 0.0