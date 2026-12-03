import core
globals().update(vars(core))

from circuits.bgr import bgr
from evaluation.specs_bgr import bgr_specs
from evaluation.validate import validate_netlist

import os
import re
import uuid
import subprocess
import numpy as np


def bgr_output_noise(
    W_mir=20.0,
    L_mir=2.0,
    W_in=10.0,
    L_in=1.0,
    W_load=10.0,
    L_load=1.0,
    W_tail=10.0,
    L_tail=1.0,
    Ibias=5e-6,
    R1=5.4e3,
    R2=51e3,
    R3=49e3,
    N_pnp=8,
    Cc=2e-12,
    Cref=5e-12,
    temperature=27,
    corner='tt'
):

    circuit = Circuit("BGR Noise")

    circuit.raw_spice += f'.lib "{_PDK_LIB}" {corner}'

    circuit.subcircuit(
        bgr(
            W_mir=W_mir,
            L_mir=L_mir,
            W_in=W_in,
            L_in=L_in,
            W_load=W_load,
            L_load=L_load,
            W_tail=W_tail,
            L_tail=L_tail,
            Ibias=Ibias,
            R1=R1,
            R2=R2,
            R3=R3,
            N_pnp=int(N_pnp),
            Cc=Cc,
            Cref=Cref
        )
    )

    circuit.X(
        'BGR',
        'bgr',
        'vin',
        'vref',
        'na',
        'nb',
        'pg'
    )

    circuit.raw_spice += f"""
Vsup vin 0 DC {bgr_specs.vin_nominal} AC 1
"""

    tag = uuid.uuid4().hex[:8]

    sp_file = f"_bgr_noise_{tag}.sp"

    netlist = str(circuit)

    # ngspice CLI rather than PySpice's shared library: libngspice-41
    # fails the run once the operating point has needed gmin stepping.
    # The integrated noise totals live in the noise2 plot, so they are
    # printed and parsed from stdout rather than written with wrdata.

    netlist += f"""
.temp {temperature}
.control
noise v(vref) Vsup dec 20 {bgr_specs.noise_fmin} {bgr_specs.noise_fmax}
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
        r"onoise_total\s*=\s*([0-9.eE+-]+)",
        result.stdout
    )

    if match is None:
        raise RuntimeError(
            "ngspice noise analysis produced no onoise_total:\n"
            + result.stdout[-2000:]
        )

    noise_rms = float(match.group(1))

    print(
        f"Output noise       = {noise_rms*1e6:.2f} uV RMS "
        f"({bgr_specs.noise_fmin:g} Hz to {bgr_specs.noise_fmax:g} Hz)"
    )

    return noise_rms
