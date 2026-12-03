import core
globals().update(vars(core))

from dataclasses import dataclass

@dataclass
class ROParams:

    Wn: float = 0.42
    Wp: float = 0.42
    L: float = 0.30088

    Cload: float = 0.0