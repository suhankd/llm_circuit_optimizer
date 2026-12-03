import core
globals().update(vars(core))

from dataclasses import dataclass

@dataclass
class ComparatorParams:

    W_clk: float = 10.0
    L_clk: float = 0.15

    W_in: float = 16.0
    L_in: float = 0.15

    W_nl: float = 4.0
    L_nl: float = 0.15

    W_pl: float = 4.0
    L_pl: float = 0.15

    W_pre: float = 2.0
    L_pre: float = 0.15

    W_prex: float = 1.0

    Cload: float = 4.0e-15