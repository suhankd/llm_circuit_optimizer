import core
globals().update(vars(core))

from circuits.ota import ota
from evaluation.specs_ota import ota_specs
from evaluation.validate import validate_netlist

import os
import re
import uuid
import subprocess
import numpy as np


def ota_input_referred_noise(
    W_in=20.0,
    L_in=1.0,
    W_mir=10.0,
    L_mir=1.0,
    W_tail=40.0,
    L_tail=1.0,
    W_bias=10.0,
    L_bias=1.0,
    W_2nd=40.0,
    L_2nd=0.5,
    W_cs=80.0,
    L_cs=1.0,
    Ibias=10e-6,
    Cc=1e-12,
    Rz=2e3,
    Vdd=None,
    temperature=27,
    corner='tt'
):

    if Vdd is None:
        Vdd = ota_specs.vdd_nominal

    circuit = Circuit("OTA Noise")

    circuit.raw_spice += f'.lib "{_PDK_LIB}" {corner}'

    circuit.subcircuit(
        ota(
            W_in=W_in,
            L_in=L_in,
            W_mir=W_mir,
            L_mir=L_mir,
            W_tail=W_tail,
            L_tail=L_tail,
            W_bias=W_bias,
            L_bias=L_bias,
            W_2nd=W_2nd,
            L_2nd=L_2nd,
            W_cs=W_cs,
            L_cs=L_cs,
            Ibias=Ibias,
            Cc=Cc,
            Rz=Rz
        )
    )

    circuit.V(
        'dd',
        'vdd',
        circuit.gnd,
        Vdd @ u_V
    )

    circuit.X(
        'OTA',
        'ota',
        'vinp',
        'vinn',
        'vout',
        'vdd',
        'n1'
    )

    circuit.C('L', 'vout', circuit.gnd, ota_specs.cload)

    circuit.raw_spice += f"""
Vinp vinp 0 DC {ota_specs.vcm} AC 1
Lfb vout vinn 1G
Cfb vinn 0 1G
"""

    tag = uuid.uuid4().hex[:8]

    sp_file = f"_ota_noise_{tag}.sp"

    netlist = str(circuit)

    # ngspice CLI rather than PySpice's shared library: libngspice-41
    # fails the run once the operating point has needed gmin stepping.
    # The integrated noise totals live in the noise2 plot, so they are
    # printed and parsed from stdout rather than written with wrdata.

    netlist += f"""
.temp {temperature}
.control
noise v(vout) Vinp dec 20 {ota_specs.noise_fmin} {ota_specs.noise_fmax}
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
        f"Input-referred noise = {noise_rms*1e6:.2f} uV RMS "
        f"({ota_specs.noise_fmin:g} Hz to {ota_specs.noise_fmax:g} Hz)"
    )

    return noise_rms
