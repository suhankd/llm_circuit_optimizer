import numpy as np
import matplotlib.pyplot as plt

# Initial-versus-optimised metric report.
#
# Each circuit's *_report_rows() turns its metrics dicts into a common
# row format; metric_report() prints the comparison table and draws the
# normalised-score bar chart. Nothing here runs SPICE or derives a
# metric — the extraction stays in the per-circuit simulation modules.
#
# Row format:
#   metric  : display name
#   unit    : display unit
#   scale   : multiply the raw SI value by this for display
#   initial : raw value before optimisation
#   final   : raw value after optimisation
#   target  : raw spec value
#   better  : "higher", "lower", "target" or "bool"
#   tol     : only for "target" — raw tolerance used for scoring

EPS = 1e-18


def _score(value, target, better, tol=None):

    if better == "bool":
        return 1.0 if value else 0.0

    if value is None or value != value:
        return 0.0

    if better == "higher":
        if target == 0:
            return 1.0
        return float(min(1.0, max(0.0, value) / target))

    if better == "lower":
        if value == float("inf"):
            return 0.0
        return float(min(1.0, target / max(abs(value), EPS)))

    if better == "target":
        band = tol if tol else max(abs(target) * 0.05, EPS)
        return float(max(0.0, 1.0 - abs(value - target) / band))

    return 0.0


def _meets(value, target, better, tol=None):

    # Whether the spec is met, as the brief states it. This is NOT _score:
    # for better="target" the score ramps linearly to 1.0 only at exact
    # equality, so a verdict of "score >= 1.0" marked a 500.000 MHz
    # oscillator against a 500 MHz target as FAIL while the 0.0003 %
    # frequency-error row on the same run read PASS.

    if better == "bool":
        return bool(value)

    if value is None or value != value:
        return False

    if better == "higher":
        return value >= target

    if better == "lower":
        return abs(value) <= target

    if better == "target":
        band = tol if tol else max(abs(target) * 0.05, EPS)
        return abs(value - target) <= band

    return False


def _fmt(value, scale, better):

    if better == "bool":
        return "YES" if value else "NO"

    if value is None or value != value:
        return "n/a"

    if value == float("inf"):
        return "inf"

    return f"{value * scale:.4g}"


def metric_report(circuit, rows, save_path=None, text_path=None):

    lines = []

    lines.append("")
    lines.append("=" * 78)
    lines.append(f"  {circuit.upper()} — initial versus optimised")
    lines.append("=" * 78)
    lines.append("")

    header = (
        f"{'Metric':<26}{'Unit':<10}"
        f"{'Initial':>12}{'Optimised':>12}{'Target':>12}  Spec"
    )

    lines.append(header)
    lines.append("-" * 78)

    meets_initial = []
    meets_final = []
    scores_initial = []
    scores_final = []
    labels = []

    for row in rows:

        better = row["better"]
        scale = row.get("scale", 1.0)
        tol = row.get("tol")

        s_i = _score(row["initial"], row["target"], better, tol)
        s_f = _score(row["final"], row["target"], better, tol)

        scores_initial.append(s_i)
        scores_final.append(s_f)
        meets_initial.append(_meets(row["initial"], row["target"], better, tol))
        meets_final.append(_meets(row["final"], row["target"], better, tol))
        labels.append(row["metric"])

        verdict = (
            "PASS" if _meets(row["final"], row["target"], better, tol)
            else "FAIL"
        )

        if better == "target":
            target_txt = _fmt(row["target"], scale, better)
        elif better == "bool":
            target_txt = "YES"
        elif better == "higher":
            target_txt = ">= " + _fmt(row["target"], scale, better)
        else:
            target_txt = "<= " + _fmt(row["target"], scale, better)

        lines.append(
            f"{row['metric']:<26}{row['unit']:<10}"
            f"{_fmt(row['initial'], scale, better):>12}"
            f"{_fmt(row['final'], scale, better):>12}"
            f"{target_txt:>12}  {verdict}"
        )

    lines.append("-" * 78)

    mean_initial = float(np.mean(scores_initial)) if scores_initial else 0.0
    mean_final = float(np.mean(scores_final)) if scores_final else 0.0

    n_pass_initial = sum(1 for m in meets_initial if m)
    n_pass_final = sum(1 for m in meets_final if m)

    lines.append(
        f"{'Specs met':<26}{'count':<10}"
        f"{n_pass_initial:>12}{n_pass_final:>12}{len(rows):>12}"
    )

    lines.append(
        f"{'Mean normalised score':<26}{'0..1':<10}"
        f"{mean_initial:>12.4f}{mean_final:>12.4f}{1.0:>12.4f}"
    )

    lines.append("=" * 78)
    lines.append("")

    text = "\n".join(lines)

    print(text)

    if text_path is not None:
        with open(text_path, "w") as f:
            f.write(text)
        print(f"[metric_report] report saved -> {text_path}")

    if save_path is not None:

        y = np.arange(len(labels))
        height = 0.38

        fig, ax = plt.subplots(
            figsize=(9, max(4.0, 0.46 * len(labels) + 2.0))
        )

        ax.barh(
            y - height / 2,
            scores_initial,
            height,
            label="initial"
        )

        ax.barh(
            y + height / 2,
            scores_final,
            height,
            label="optimised"
        )

        ax.axvline(
            1.0,
            linestyle="--",
            linewidth=1,
            color="gray",
            label="spec met"
        )

        ax.set_yticks(y)
        ax.set_yticklabels(labels, fontsize=9)
        ax.invert_yaxis()

        ax.set_xlim(0, 1.15)
        ax.set_xlabel("Normalised score (1.0 = spec met)")

        ax.set_title(
            f"{circuit} — initial {mean_initial:.3f} "
            f"-> optimised {mean_final:.3f} "
            f"({n_pass_initial}/{len(rows)} -> {n_pass_final}/{len(rows)} specs)"
        )

        ax.grid(True, axis="x", alpha=0.3)
        ax.legend(loc="lower right")

        plt.tight_layout()

        fig.savefig(save_path, dpi=140, bbox_inches="tight")
        print(f"[metric_report] chart saved -> {save_path}")

        plt.close(fig)

    return {
        "rows": rows,
        "scores_initial": scores_initial,
        "scores_final": scores_final,
        "mean_initial": mean_initial,
        "mean_final": mean_final,
        "n_pass_initial": n_pass_initial,
        "n_pass_final": n_pass_final,
        "n_metrics": len(rows),
        "text": text,
    }


def ldo_report_rows(initial, final):

    from evaluation.specs_ldo import ldo_specs

    i_dc, i_ac, i_tr = initial
    f_dc, f_ac, f_tr = final

    return [
        dict(metric="Output voltage", unit="mV", scale=1e3,
             initial=i_dc["vout_noload"], final=f_dc["vout_noload"],
             target=ldo_specs.vout_target, better="target",
             tol=0.05 * ldo_specs.vout_target),
        dict(metric="Dropout voltage", unit="mV", scale=1e3,
             initial=i_dc["dropout"], final=f_dc["dropout"],
             target=ldo_specs.dropout_max, better="lower"),
        dict(metric="Load regulation", unit="mV", scale=1e3,
             initial=i_dc["load_regulation"], final=f_dc["load_regulation"],
             target=ldo_specs.load_regulation_max, better="lower"),
        dict(metric="Line regulation", unit="mV", scale=1e3,
             initial=i_dc["line_regulation"], final=f_dc["line_regulation"],
             target=ldo_specs.line_regulation_max, better="lower"),
        dict(metric="Phase margin (worst)", unit="deg", scale=1.0,
             initial=i_ac["phase_margin"], final=f_ac["phase_margin"],
             target=ldo_specs.phase_margin_min, better="higher"),
        dict(metric="Quiescent current", unit="uA", scale=1e6,
             initial=i_dc["iq"], final=f_dc["iq"],
             target=ldo_specs.iq_max, better="lower"),
        dict(metric="Transient deviation", unit="mV", scale=1e3,
             initial=i_tr["deviation"], final=f_tr["deviation"],
             target=ldo_specs.transient_deviation_max, better="lower"),
        dict(metric="Settling time", unit="us", scale=1e6,
             initial=i_tr["settling_time"], final=f_tr["settling_time"],
             target=ldo_specs.settling_time_max, better="lower"),
        dict(metric="Power (full load)", unit="mW", scale=1e3,
             initial=i_dc["power"], final=f_dc["power"],
             target=ldo_specs.power_max, better="lower"),
    ]


def bgr_report_rows(initial, final):

    from evaluation.specs_bgr import bgr_specs

    i_dc, i_tp, i_ps, i_no, i_su = initial
    f_dc, f_tp, f_ps, f_no, f_su = final

    return [
        dict(metric="Reference voltage", unit="mV", scale=1e3,
             initial=i_dc["vref"], final=f_dc["vref"],
             target=bgr_specs.vref_target, better="target",
             tol=0.05 * bgr_specs.vref_target),
        dict(metric="Temperature coefficient", unit="ppm/C", scale=1.0,
             initial=i_tp["tc_ppm"], final=f_tp["tc_ppm"],
             target=bgr_specs.tc_max, better="lower"),
        dict(metric="Vref max over temp", unit="mV", scale=1e3,
             initial=i_tp["vref_max"], final=f_tp["vref_max"],
             target=bgr_specs.vref_target, better="target",
             tol=0.05 * bgr_specs.vref_target),
        dict(metric="Vref min over temp", unit="mV", scale=1e3,
             initial=i_tp["vref_min"], final=f_tp["vref_min"],
             target=bgr_specs.vref_target, better="target",
             tol=0.05 * bgr_specs.vref_target),
        dict(metric="Line regulation", unit="mV/V", scale=1e3,
             initial=i_dc["line_regulation"], final=f_dc["line_regulation"],
             target=bgr_specs.line_regulation_max, better="lower"),
        dict(metric="PSRR at 100 Hz", unit="dB", scale=1.0,
             initial=i_ps["psrr_at_100hz"], final=f_ps["psrr_at_100hz"],
             target=bgr_specs.psrr_min_db, better="higher"),
        dict(metric="Output noise", unit="uV", scale=1e6,
             initial=i_no, final=f_no,
             target=bgr_specs.noise_max, better="lower"),
        dict(metric="Quiescent current", unit="uA", scale=1e6,
             initial=i_dc["iq"], final=f_dc["iq"],
             target=bgr_specs.iq_max, better="lower"),
        dict(metric="Startup", unit="-", scale=1.0,
             initial=i_su["started"], final=f_su["started"],
             target=True, better="bool"),
        dict(metric="Power", unit="uW", scale=1e6,
             initial=i_dc["power"], final=f_dc["power"],
             target=bgr_specs.power_max, better="lower"),
    ]


def ota_report_rows(initial, final):

    from evaluation.specs_ota import ota_specs

    i_fr, i_tr, i_dc, i_no = initial
    f_fr, f_tr, f_dc, f_no = final

    return [
        dict(metric="DC gain", unit="dB", scale=1.0,
             initial=i_fr["dc_gain"], final=f_fr["dc_gain"],
             target=ota_specs.dc_gain_min_db, better="higher"),
        dict(metric="Unity-gain bandwidth", unit="MHz", scale=1e-6,
             initial=i_fr["ugb"], final=f_fr["ugb"],
             target=ota_specs.ugb_min, better="higher"),
        dict(metric="Phase margin", unit="deg", scale=1.0,
             initial=i_fr["phase_margin"], final=f_fr["phase_margin"],
             target=ota_specs.phase_margin_min, better="higher"),
        dict(metric="Slew rate", unit="V/us", scale=1e-6,
             initial=i_tr["slew_rate"], final=f_tr["slew_rate"],
             target=ota_specs.slew_rate_min, better="higher"),
        dict(metric="Settling time", unit="ns", scale=1e9,
             initial=i_tr["settling_time"], final=f_tr["settling_time"],
             target=ota_specs.settling_time_max, better="lower"),
        dict(metric="Input-referred noise", unit="uV", scale=1e6,
             initial=i_no, final=f_no,
             target=ota_specs.noise_max, better="lower"),
        dict(metric="Output swing", unit="Vpp", scale=1.0,
             initial=i_dc["output_swing"], final=f_dc["output_swing"],
             target=ota_specs.output_swing_min, better="higher"),
        dict(metric="Power", unit="uW", scale=1e6,
             initial=i_dc["power"], final=f_dc["power"],
             target=ota_specs.power_max, better="lower"),
    ]


def comparator_report_rows(initial, final):

    from evaluation.specs_comparator import comparator_specs

    i_tr, i_of, i_no = initial
    f_tr, f_of, f_no = final

    return [
        dict(metric="Propagation delay", unit="ps", scale=1e12,
             initial=i_tr["delay"], final=f_tr["delay"],
             target=comparator_specs.delay_max, better="lower"),
        dict(metric="Input-referred offset", unit="mV", scale=1e3,
             initial=abs(i_of["offset"]), final=abs(f_of["offset"]),
             target=comparator_specs.offset_max, better="lower"),
        dict(metric="Input-referred noise", unit="mV", scale=1e3,
             initial=i_no, final=f_no,
             target=comparator_specs.noise_max, better="lower"),
        dict(metric="Average power", unit="uW", scale=1e6,
             initial=i_tr["power"], final=f_tr["power"],
             target=comparator_specs.power_max, better="lower"),
        dict(metric="Energy per comparison", unit="fJ", scale=1e15,
             initial=i_tr["energy"], final=f_tr["energy"],
             target=comparator_specs.energy_max, better="lower"),
        dict(metric="Reset time", unit="ps", scale=1e12,
             initial=i_tr["reset_time"], final=f_tr["reset_time"],
             target=comparator_specs.reset_time_max, better="lower"),
        dict(metric="Resolves both polarities", unit="-", scale=1.0,
             initial=i_tr["correct"], final=f_tr["correct"],
             target=True, better="bool"),
    ]


def ro_report_rows(initial, final):

    from evaluation.specs_ro import ro_specs

    i_tr, i_pvt = initial
    f_tr, f_pvt = final

    rows = [
        dict(metric="Oscillation frequency", unit="MHz", scale=1e-6,
             initial=i_tr["frequency"], final=f_tr["frequency"],
             target=ro_specs.frequency_target, better="target",
             tol=ro_specs.frequency_error_max * ro_specs.frequency_target),
        dict(metric="Frequency error", unit="%", scale=100.0,
             initial=i_tr["frequency_error"], final=f_tr["frequency_error"],
             target=ro_specs.frequency_error_max, better="lower"),
        dict(metric="Average power", unit="uW", scale=1e6,
             initial=i_tr["power"], final=f_tr["power"],
             target=ro_specs.power_max, better="lower"),
        dict(metric="Startup time", unit="ns", scale=1e9,
             initial=i_tr["startup_time"], final=f_tr["startup_time"],
             target=ro_specs.startup_time_max, better="lower"),
        dict(metric="Average stage delay", unit="ps", scale=1e12,
             initial=i_tr["stage_delay"], final=f_tr["stage_delay"],
             target=1.0 / (2.0 * ro_specs.n_stages
                           * ro_specs.frequency_target),
             better="target",
             tol=0.05 / (2.0 * ro_specs.n_stages
                         * ro_specs.frequency_target)),
    ]

    if i_pvt is not None and f_pvt is not None:
        rows.append(
            dict(metric="PVT frequency variation", unit="%", scale=100.0,
                 initial=i_pvt["pvt_variation"],
                 final=f_pvt["pvt_variation"],
                 target=ro_specs.pvt_variation_max, better="lower")
        )

    return rows


def convergence_plot(circuit, history, save_path=None, json_path=None):

    # Reward against iteration. The 5-iteration pilot showed the loop can
    # diverge (the OTA fell from 0.914 to 0.437, ending with less DC gain
    # than it started with), so the trajectory matters as much as the
    # final number and the best iteration is marked explicitly.

    if not history:
        print(f"[convergence_plot] {circuit}: empty history, nothing to plot")
        return None

    iters = [h["iteration"] for h in history]
    rewards = [h["reward"] for h in history]

    best_i = int(np.argmax(rewards))

    summary = {
        "circuit": circuit,
        "iterations": iters,
        "rewards": rewards,
        "best_iteration": iters[best_i],
        "best_reward": rewards[best_i],
        "final_iteration": iters[-1],
        "final_reward": rewards[-1],
        "diverged": bool(rewards[-1] < rewards[0] - 1e-9),
        "params_best": history[best_i].get("params"),
        "params_final": history[-1].get("params"),
    }

    print(
        f"[convergence_plot] {circuit}: best R = {summary['best_reward']:.4f} "
        f"at iteration {summary['best_iteration']}, "
        f"final R = {summary['final_reward']:.4f}"
        + ("  (DIVERGED from start)" if summary["diverged"] else "")
    )

    if json_path is not None:
        import json
        with open(json_path, "w") as f:
            json.dump(summary, f, indent=2, default=str)
        print(f"[convergence_plot] history saved -> {json_path}")

    if save_path is not None:

        fig, ax = plt.subplots(figsize=(8, 4.5))

        ax.plot(iters, rewards, marker="o", linewidth=1.8, label="reward")

        ax.scatter(
            [iters[best_i]],
            [rewards[best_i]],
            s=140,
            marker="*",
            zorder=5,
            label=f"best (iter {iters[best_i]}, R={rewards[best_i]:.4f})"
        )

        ax.axhline(
            rewards[0],
            linestyle=":",
            linewidth=1,
            color="gray",
            label=f"start (R={rewards[0]:.4f})"
        )

        ax.axhline(
            1.0,
            linestyle="--",
            linewidth=1,
            color="green",
            label="all specs met"
        )

        ax.set_xlabel("LLM iteration")
        ax.set_ylabel("Composite reward R")
        ax.set_xticks(iters)
        ax.set_ylim(0, 1.08)
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=8, loc="lower right")

        ax.set_title(f"{circuit} — LLM optimization trajectory")

        plt.tight_layout()
        fig.savefig(save_path, dpi=140, bbox_inches="tight")
        print(f"[convergence_plot] chart saved -> {save_path}")
        plt.close(fig)

    return summary
