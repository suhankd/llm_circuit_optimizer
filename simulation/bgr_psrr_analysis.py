import core
globals().update(vars(core))

from circuits.bgr import bgr
from evaluation.specs_bgr import bgr_specs
from evaluation.validate import validate_netlist

import os
import uuid
import subprocess
import numpy as np
import matplotlib.pyplot as plt


def bgr_psrr_analysis(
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
    save_path=None,
    temperature=27,
    corner='tt'
):

    circuit = Circuit("BGR PSRR")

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

    sp_file = f"_bgr_psrr_{tag}.sp"
    data_file = f"_bgr_psrr_{tag}.txt"

    netlist = str(circuit)

    # ngspice CLI rather than PySpice's shared library: the bandgap's
    # regulation loop needs gmin stepping, which libngspice-41 does not
    # survive.

    netlist += f"""
.temp {temperature}
.control
set filetype=ascii
ac dec 20 1 10e6
set wr_singlescale
set wr_vecnames
wrdata {data_file} v(vref)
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

    if result.returncode != 0 or not os.path.exists(data_file):

        for fn in (sp_file, data_file):
            if os.path.exists(fn):
                os.remove(fn)

        raise RuntimeError(
            f"ngspice failed (rc={result.returncode}):\n"
            f"{result.stderr}"
        )

    data = np.loadtxt(data_file, skiprows=1)

    for fn in (sp_file, data_file):
        if os.path.exists(fn):
            os.remove(fn)

    freq = data[:, 0]
    vref_ac = data[:, 1] + 1j * data[:, 2]

    psrr_db = -20 * np.log10(np.abs(vref_ac))

    psrr_at_spec = float(
        np.interp(
            np.log10(bgr_specs.psrr_frequency),
            np.log10(freq),
            psrr_db
        )
    )

    psrr_dc = float(psrr_db[0])
    psrr_min = float(np.min(psrr_db))

    metrics = {
        "freq": freq,
        "psrr_db": psrr_db,
        "psrr_at_100hz": psrr_at_spec,
        "psrr_dc": psrr_dc,
        "psrr_min": psrr_min,
    }

    metrics["psrr_pass"] = psrr_at_spec >= bgr_specs.psrr_min_db

    print(f"PSRR @ DC          = {psrr_dc:.2f} dB")
    print(f"PSRR @ 100 Hz      = {psrr_at_spec:.2f} dB")
    print(f"PSRR worst case    = {psrr_min:.2f} dB")

    fig, ax = plt.subplots(figsize=(8, 5))

    ax.semilogx(freq, psrr_db, linewidth=2)

    ax.axhline(
        bgr_specs.psrr_min_db,
        linestyle="--",
        linewidth=1,
        color="gray",
        label="40 dB spec"
    )

    ax.axvline(
        bgr_specs.psrr_frequency,
        linestyle=":",
        linewidth=1,
        color="gray"
    )

    ax.scatter(
        bgr_specs.psrr_frequency,
        psrr_at_spec,
        s=60,
        zorder=5,
        label=f"100 Hz: {psrr_at_spec:.1f} dB"
    )

    ax.set_xlabel("Frequency (Hz)")
    ax.set_ylabel("PSRR (dB)")
    ax.set_title("BGR power-supply rejection")

    ax.grid(True, which="both")
    ax.legend()

    if save_path is not None:
        fig.savefig(save_path, dpi=120, bbox_inches="tight")
        print(f"[bgr_psrr_analysis] plot saved -> {save_path}")

    plt.close(fig)

    return metrics
