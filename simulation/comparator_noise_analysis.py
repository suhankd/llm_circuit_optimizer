import core
globals().update(vars(core))

from circuits.comparator import comparator
from evaluation.specs_comparator import comparator_specs
from evaluation.validate import validate_netlist

import os
import re
import uuid
import subprocess
import numpy as np


def comparator_input_referred_noise(
    W_clk=10.0,
    L_clk=0.15,
    W_in=8.0,
    L_in=0.15,
    W_nl=4.0,
    L_nl=0.15,
    W_pl=4.0,
    L_pl=0.15,
    W_pre=2.0,
    L_pre=0.15,
    W_prex=1.0,
    Cload=5e-15,
    Vdd=None,
    temperature=27,
    corner='tt'
):

    # A clocked comparator has no small-signal operating point while the latch
    # regenerates, so the integrating phase is what gets measured.

    if Vdd is None:
        Vdd = comparator_specs.vdd_nominal

    circuit = Circuit("Comparator Noise")

    circuit.raw_spice += f'.lib "{_PDK_LIB}" {corner}'

    circuit.subcircuit(
        comparator(
            W_clk=W_clk,
            L_clk=L_clk,
            W_in=W_in,
            L_in=L_in,
            W_nl=W_nl,
            L_nl=L_nl,
            W_pl=W_pl,
            L_pl=L_pl,
            W_pre=W_pre,
            L_pre=L_pre,
            W_prex=W_prex,
            Cload=Cload
        )
    )

    circuit.X(
        'CMP',
        'comparator',
        'vinp',
        'vinn',
        'clk',
        'vdd',
        'outp',
        'outn',
        'dp',
        'dn'
    )

    circuit.raw_spice += f"""
Vsup vdd 0 DC {Vdd}
Vclk clk 0 DC {Vdd}
Vhp outp 0 DC {Vdd * 0.75:.6f}
Vhn outn 0 DC {Vdd * 0.75:.6f}
Vcm vinp 0 DC {comparator_specs.vcm}
Vdiff vinn vinp DC 0 AC 1
"""

    tag = uuid.uuid4().hex[:8]

    sp_file = f"_cmp_noise_{tag}.sp"

    netlist = str(circuit)

    # ngspice CLI rather than PySpice's shared library: libngspice 41
    # aborts after gmin stepping on this netlist, the CLI (47) does not.

    netlist += f"""
.temp {temperature}
.control
noise v(dp,dn) Vdiff dec 20 {comparator_specs.noise_fmin} {comparator_specs.noise_fmax}
setplot noise2
print inoise_total onoise_total
.endc
"""

    validate_netlist(netlist)

    with open(sp_file, "w") as f:
        f.write(netlist)

    result = subprocess.run(
        ["ngspice", "-b", sp_file],
        capture_output=True,
        text=True
    )

    if os.path.exists(sp_file):
        os.remove(sp_file)

    if result.returncode != 0:
        raise RuntimeError(
            f"ngspice failed (rc={result.returncode}):\n"
            f"{result.stderr}"
        )

    match = re.search(
        r"inoise_total\s*=\s*([0-9.eE+-]+)",
        result.stdout
    )

    if match is None:
        raise RuntimeError(
            "ngspice noise analysis produced no inoise_total:\n"
            + result.stdout[-2000:]
        )

    noise_rms = float(match.group(1))

    print(
        f"Input-referred noise = {noise_rms*1e3:.4f} mV RMS "
        f"({comparator_specs.noise_fmin:g} Hz to "
        f"{comparator_specs.noise_fmax:g} Hz)"
    )

    return noise_rms
