import core
globals().update(vars(core))

from dataclasses import dataclass

@dataclass
class ComparatorParams:

    W_clk: float = 10.0
    L_clk: float = 0.15

    W_in: float = 32.0
    L_in: float = 0.15

    W_nl: float = 6.0
    L_nl: float = 0.15

    W_pl: float = 6.0
    L_pl: float = 0.15

    W_pre: float = 4.0
    L_pre: float = 0.15

    W_prex: float = 2.0

    Cload: float = 6.0e-15