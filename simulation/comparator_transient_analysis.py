import core
globals().update(vars(core))

from circuits.comparator import comparator
from evaluation.specs_comparator import comparator_specs
from evaluation.validate import validate_netlist

import os
import uuid
import subprocess
import numpy as np
import matplotlib.pyplot as plt

N_CYCLES = 4
MEASURE_CYCLE = 2
T_EDGE = 20e-12
T_STEPSIZE = 0.5e-12


def _cross(time, v, level, t_from, rising=True):

    idx = np.where(time >= t_from)[0]

    if len(idx) < 2:
        return None

    i0 = idx[0]

    for i in range(i0, len(time) - 1):

        a, b = v[i], v[i + 1]

        if rising and a < level <= b:
            pass
        elif (not rising) and a > level >= b:
            pass
        else:
            continue

        if b == a:
            return float(time[i])

        frac = (level - a) / (b - a)

        return float(time[i] + frac * (time[i + 1] - time[i]))

    return None


def comparator_raw_transient(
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
    vin_diff=None,
    n_cycles=N_CYCLES,
    Vdd=None,
    temperature=27,
    corner='tt'
):

    if Vdd is None:
        Vdd = comparator_specs.vdd_nominal

    if vin_diff is None:
        vin_diff = comparator_specs.vin_diff

    t_clk = 1.0 / comparator_specs.clock_frequency
    t_end = n_cycles * t_clk

    circuit = Circuit("StrongARM Comparator Transient")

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

    vcm = comparator_specs.vcm

    circuit.raw_spice += f"""
Vsup vdd 0 DC {Vdd}
Vinp vinp 0 DC {vcm + vin_diff / 2.0:.9f}
Vinn vinn 0 DC {vcm - vin_diff / 2.0:.9f}
Vclk clk 0 PULSE(
+ 0
+ {Vdd}
+ 0
+ {T_EDGE:.9e}
+ {T_EDGE:.9e}
+ {t_clk / 2.0 - T_EDGE:.9e}
+ {t_clk:.9e})
"""

    tag = uuid.uuid4().hex[:8]

    sp_file = f"_cmp_tran_{tag}.sp"
    data_file = f"_cmp_tran_{tag}.txt"

    netlist = str(circuit)

    netlist += f"""
.temp {temperature}
.control
set filetype=ascii
tran {T_STEPSIZE:.9e} {t_end:.9e}
set wr_singlescale
set wr_vecnames
wrdata {data_file} v(outp) v(outn) v(clk) i(Vsup)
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

    return {
        "time": data[:, 0],
        "outp": data[:, 1],
        "outn": data[:, 2],
        "clk": data[:, 3],
        "isup": np.abs(data[:, 4]),
        "t_clk": t_clk,
        "t_end": t_end,
        "vdd": Vdd,
        "vin_diff": vin_diff,
    }


def comparator_transient_analysis(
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
    vin_diff=None,
    save_path=None,
    Vdd=None,
    temperature=27,
    corner='tt'
):

    raw = comparator_raw_transient(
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
        Cload=Cload,
        vin_diff=vin_diff,
        Vdd=Vdd,
        temperature=temperature,
        corner=corner
    )

    time = raw["time"]
    outp = raw["outp"]
    outn = raw["outn"]
    clk = raw["clk"]
    isup = raw["isup"]

    vdd = raw["vdd"]
    t_clk = raw["t_clk"]
    vin_diff = raw["vin_diff"]

    half = vdd / 2.0

    # Evaluate the steady-state cycle, not the first one.

    t_rise = _cross(
        time,
        clk,
        half,
        MEASURE_CYCLE * t_clk,
        rising=True
    )

    if t_rise is None:
        raise RuntimeError(
            "comparator_transient_analysis: no clock rising edge found"
        )

    t_fall = _cross(time, clk, half, t_rise + T_EDGE, rising=False)

    if t_fall is None:
        t_fall = t_rise + t_clk / 2.0

    diff = outp - outn

    signed = diff if vin_diff >= 0 else -diff

    t_decide = _cross(
        time,
        signed,
        comparator_specs.delay_threshold,
        t_rise,
        rising=True
    )

    if t_decide is None:
        delay = float("inf")
    else:
        delay = float(t_decide - t_rise)

    # Decision sampled just before the clock falls.

    i_sample = int(np.argmin(np.abs(time - (t_fall - 50e-12))))

    decision = bool(diff[i_sample] > 0)
    expected = bool(vin_diff > 0)
    correct = decision == expected

    # Reset: both outputs back above reset_level * vdd after the
    # falling clock edge.

    level = comparator_specs.reset_level * vdd

    reset_mask = time >= t_fall

    t_reset_window = time[reset_mask]
    op = outp[reset_mask]
    on = outn[reset_mask]

    both_high = np.where((op >= level) & (on >= level))[0]

    if len(both_high) == 0:
        reset_time = float("inf")
    else:
        reset_time = float(t_reset_window[both_high[0]] - t_fall)

    # Average power over whole steady-state cycles.

    p_mask = (time >= t_clk) & (time <= raw["t_end"])

    t_p = time[p_mask]
    i_p = isup[p_mask]

    if len(t_p) > 2:
        charge = float(np.trapz(i_p, t_p))
        power = vdd * charge / (t_p[-1] - t_p[0])
    else:
        power = 0.0

    energy = power / comparator_specs.clock_frequency

    metrics = {
        "time": time,
        "outp": outp,
        "outn": outn,
        "clk": clk,
        "vin_diff": vin_diff,
        "delay": delay,
        "reset_time": reset_time,
        "power": power,
        "energy": energy,
        "decision": decision,
        "correct": correct,
    }

    metrics["delay_pass"] = delay <= comparator_specs.delay_max
    metrics["reset_pass"] = reset_time <= comparator_specs.reset_time_max
    metrics["power_pass"] = power <= comparator_specs.power_max
    metrics["energy_pass"] = energy <= comparator_specs.energy_max

    metrics["passed"] = all(
        metrics[k] for k in (
            "delay_pass",
            "reset_pass",
            "power_pass",
            "energy_pass",
            "correct",
        )
    )

    print(f"Vin diff           = {vin_diff*1e3:+.2f} mV")
    print(f"Propagation delay  = {delay*1e12:.1f} ps")
    print(f"Reset time         = {reset_time*1e12:.1f} ps")
    print(f"Average power      = {power*1e6:.3f} uW")
    print(f"Energy/comparison  = {energy*1e15:.3f} fJ")
    print(f"Decision           = {'outp high' if decision else 'outn high'} "
          f"[{'CORRECT' if correct else 'WRONG'}]")

    if save_path is not None:

        fig, (ax_o, ax_c) = plt.subplots(
            2,
            1,
            figsize=(9, 6),
            sharex=True
        )

        ax_o.plot(time * 1e9, outp, linewidth=1.5, label="outp")
        ax_o.plot(time * 1e9, outn, linewidth=1.5, label="outn")

        ax_o.axhline(
            comparator_specs.delay_threshold,
            linestyle="--",
            linewidth=1,
            color="gray"
        )

        ax_o.set_ylabel("Output (V)")
        ax_o.grid(True)
        ax_o.legend()

        ax_o.set_title(
            f"StrongARM comparator, vin_diff = {vin_diff*1e3:+.1f} mV — "
            f"delay {delay*1e12:.0f} ps, reset {reset_time*1e12:.0f} ps, "
            f"{power*1e6:.1f} uW"
        )

        ax_c.plot(time * 1e9, clk, linewidth=1.5, color="k")
        ax_c.set_xlabel("Time (ns)")
        ax_c.set_ylabel("Clock (V)")
        ax_c.grid(True)

        plt.tight_layout()

        fig.savefig(save_path, dpi=120, bbox_inches="tight")
        print(f"[comparator_transient_analysis] plot saved -> {save_path}")

        plt.close(fig)

    return metrics


def comparator_both_polarities(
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
    save_path=None,
    Vdd=None,
    temperature=27,
    corner='tt'
):

    kwargs = dict(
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
        Cload=Cload,
        Vdd=Vdd,
        temperature=temperature,
        corner=corner
    )

    vd = comparator_specs.vin_diff

    print("-- positive input differential --")

    pos = comparator_transient_analysis(
        vin_diff=+vd,
        save_path=save_path,
        **kwargs
    )

    print("-- negative input differential --")

    neg = comparator_transient_analysis(
        vin_diff=-vd,
        save_path=None,
        **kwargs
    )

    metrics = {
        "positive": pos,
        "negative": neg,
        "delay": max(pos["delay"], neg["delay"]),
        "reset_time": max(pos["reset_time"], neg["reset_time"]),
        "power": max(pos["power"], neg["power"]),
        "energy": max(pos["energy"], neg["energy"]),
        "correct": pos["correct"] and neg["correct"],
    }

    metrics["delay_pass"] = (
        metrics["delay"] <= comparator_specs.delay_max
    )

    metrics["reset_pass"] = (
        metrics["reset_time"] <= comparator_specs.reset_time_max
    )

    metrics["power_pass"] = (
        metrics["power"] <= comparator_specs.power_max
    )

    metrics["energy_pass"] = (
        metrics["energy"] <= comparator_specs.energy_max
    )

    metrics["passed"] = all(
        metrics[k] for k in (
            "delay_pass",
            "reset_pass",
            "power_pass",
            "energy_pass",
            "correct",
        )
    )

    print(f"Worst-case delay   = {metrics['delay']*1e12:.1f} ps")
    print(f"Worst-case reset   = {metrics['reset_time']*1e12:.1f} ps")
    print(f"Both polarities    = "
          f"{'RESOLVED CORRECTLY' if metrics['correct'] else 'FAILED'}")

    return metrics
