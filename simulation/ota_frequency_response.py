import core
globals().update(vars(core))

from circuits.ota import ota
from evaluation.specs_ota import ota_specs
from evaluation.validate import validate_netlist

import os
import uuid
import subprocess
import numpy as np
import matplotlib.pyplot as plt


def ota_frequency_response(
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
    save_path=None,
    Vdd=None,
    temperature=27,
    corner='tt'
):

    # Open-loop gain with the DC loop closed through a 1 GH inductor:
    # that keeps the operating point at vcm without needing an
    # impossibly precise input offset, while at AC the inverting input
    # is grounded through the 1 GF capacitor.
    #
    # Run through the ngspice CLI rather than PySpice's shared library:
    # closing this loop puts the OTA in its high-gain region, the
    # operating point then needs gmin stepping, and the libngspice-41
    # that PySpice binds to fails the run immediately after gmin
    # stepping completes. The CLI (ngspice 47) handles it, and this is
    # the same .control + wrdata route the equaliser's hd3_analysis and
    # eye_analysis already use.

    if Vdd is None:
        Vdd = ota_specs.vdd_nominal

    circuit = Circuit("OTA AC")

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

    sp_file = f"_ota_ac_{tag}.sp"
    data_file = f"_ota_ac_{tag}.txt"

    netlist = str(circuit)

    netlist += f"""
.temp {temperature}
.control
set filetype=ascii
ac dec 50 1 1G
set wr_singlescale
set wr_vecnames
wrdata {data_file} v(vout) v(vinn)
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

    # wrdata writes a complex vector as a real and an imaginary column
    freq = data[:, 0]
    gain = data[:, 1] + 1j * data[:, 2]

    gain_db = 20 * np.log10(np.abs(gain))

    phase = np.unwrap(np.angle(gain)) * 180.0 / np.pi

    dc_gain = float(gain_db[0])

    ugb = 0.0
    phase_margin = 0.0

    below = np.where(gain_db < 0.0)[0]

    if len(below) > 0 and below[0] > 0:

        i = below[0]

        g1, g2 = gain_db[i - 1], gain_db[i]
        f1, f2 = np.log10(freq[i - 1]), np.log10(freq[i])
        p1, p2 = phase[i - 1], phase[i]

        frac = g1 / (g1 - g2)

        ugb = float(10 ** (f1 + frac * (f2 - f1)))
        phase_at_ugb = float(p1 + frac * (p2 - p1))

        phase_margin = 180.0 + phase_at_ugb

    # 3 dB bandwidth of the open-loop response
    f3db = 0.0

    under = np.where(gain_db < dc_gain - 3.0)[0]

    if len(under) > 0:
        f3db = float(freq[under[0]])

    metrics = {
        "freq": freq,
        "gain_db": gain_db,
        "phase": phase,
        "dc_gain": dc_gain,
        "ugb": ugb,
        "phase_margin": phase_margin,
        "f3db": f3db,
    }

    metrics["dc_gain_pass"] = dc_gain >= ota_specs.dc_gain_min_db
    metrics["ugb_pass"] = ugb >= ota_specs.ugb_min

    metrics["phase_margin_pass"] = (
        phase_margin >= ota_specs.phase_margin_min
    )

    print(f"DC gain            = {dc_gain:.2f} dB")
    print(f"Unity-gain BW      = {ugb/1e6:.3f} MHz")
    print(f"Phase margin       = {phase_margin:.2f} deg")
    print(f"Open-loop f3dB     = {f3db/1e3:.3f} kHz")

    fig, (ax_mag, ax_ph) = plt.subplots(
        2,
        1,
        figsize=(8, 7),
        sharex=True
    )

    ax_mag.semilogx(freq, gain_db, linewidth=2)
    ax_mag.axhline(0, linestyle="--", linewidth=1, color="gray")

    if ugb > 0:
        ax_mag.axvline(ugb, linestyle=":", linewidth=1, color="gray")

    ax_mag.set_ylabel("Gain (dB)")
    ax_mag.grid(True, which="both")

    ax_mag.set_title(
        f"OTA open-loop response — A0 = {dc_gain:.1f} dB, "
        f"UGB = {ugb/1e6:.1f} MHz, PM = {phase_margin:.1f} deg"
    )

    ax_ph.semilogx(freq, phase, linewidth=2)

    ax_ph.axhline(-120, linestyle="--", linewidth=1, color="gray")

    if ugb > 0:
        ax_ph.axvline(ugb, linestyle=":", linewidth=1, color="gray")

    ax_ph.set_xlabel("Frequency (Hz)")
    ax_ph.set_ylabel("Phase (deg)")
    ax_ph.grid(True, which="both")

    plt.tight_layout()

    if save_path is not None:
        fig.savefig(save_path, dpi=120, bbox_inches="tight")
        print(f"[ota_frequency_response] plot saved -> {save_path}")

    plt.close(fig)

    return metrics
