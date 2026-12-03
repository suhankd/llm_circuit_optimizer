"""
llm_optimizer_ldo.py  –  DeepSeek feedback loop for LDO sizing.

Same loop as llm_optimizer.py, with the LDO analyses in place of the
CTLE ones:
  1. Run ldo_dc_analysis()        -> DC plot + Vout/dropout/regulation/Iq
  2. Run ldo_stability_analysis() -> loop-gain plot + worst-case PM
  3. Run ldo_load_transient()     -> transient plot + over/undershoot, ts
  4. Send plots + metrics + current params to DeepSeek (vision API)
  5. Parse the returned params_ldo.py code block and overwrite it
  6. Reload params for the next iteration
"""

import os
import re
import base64
import importlib
from pathlib import Path

import time

from openai import OpenAI, APIError

import core

# vars(core) carries core's own __name__ and __file__, so splatting it into
# this module's globals would overwrite them -- which silently makes
# `__name__ == "__main__"` false and stops the script from running at all.
# (That is why the original llm_optimizer.py calls run() unguarded.)
# Save and restore them around the update.
_MODULE_NAME = __name__
_MODULE_FILE = __file__

globals().update(vars(core))

__name__ = _MODULE_NAME
__file__ = _MODULE_FILE

from evaluation.specs_ldo import ldo_specs, ldo_bounds
from evaluation.validate import validate_params

from simulation.ldo_dc_analysis import ldo_dc_analysis
from simulation.ldo_ac_analysis import ldo_stability_analysis
from simulation.ldo_transient_analysis import ldo_load_transient

PARAMS_FILE  = Path("evaluation/params_ldo.py")
SPECS_FILE   = Path("evaluation/specs_ldo.py")
PLOTS_DIR    = Path("ldo_plots")
N_ITERATIONS = 20

PARAM_NAMES = (
    "W_pass", "L_pass", "nf_pass", "M_pass",
    "W_in", "L_in", "W_mir", "L_mir",
    "W_tail", "L_tail", "W_bias", "L_bias",
    "Ibias", "Rfb_top", "Rfb_bot", "Rc", "Cc", "Cout",
)


def read_file(path: Path) -> str:
    return path.read_text()


def write_params(new_content: str):
    PARAMS_FILE.write_text(new_content)
    print("[llm_optimizer_ldo] params_ldo.py updated.\n")


def extract_code_block(text: str) -> str | None:
    match = re.search(r"```python\s*(.*?)```", text, re.DOTALL)
    return match.group(1).strip() if match else None


def load_params():
    import sys

    if "evaluation.params_ldo" in sys.modules:
        del sys.modules["evaluation.params_ldo"]

    from evaluation.params_ldo import LDOParams
    return LDOParams()


def params_kwargs(params) -> dict:
    return {name: getattr(params, name) for name in PARAM_NAMES}


def encode_image(path: Path) -> str:
    return base64.standard_b64encode(path.read_bytes()).decode("utf-8")


def bounds_table(bounds: dict) -> str:
    rows = ["| Parameter | Min | Max |", "|---|---|---|"]
    for name, (lo, hi) in bounds.items():
        rows.append(f"| {name} | {lo:g} | {hi:g} |")
    return "\n".join(rows)


def compute_composite_reward(
    dc_metrics: dict,
    ac_metrics: dict,
    tran_metrics: dict
) -> float:
    """
    Composite reward R in [0, 1] for the LDO:
      R = 1/7 * [ S_vout + S_drop + S_loadreg + S_linereg
                  + S_pm + S_iq + S_tran ]
    Each term saturates at 1 once the corresponding spec is met.
    """
    eps = 1e-12

    vout_err = dc_metrics.get("vout_error", 1.0)
    S_vout = max(0.0, 1.0 - vout_err / (0.05 * ldo_specs.vout_target))

    S_drop = min(
        1.0,
        ldo_specs.dropout_max / max(dc_metrics.get("dropout", 1.0), eps)
    )

    S_loadreg = min(
        1.0,
        ldo_specs.load_regulation_max
        / max(dc_metrics.get("load_regulation", 1.0), eps)
    )

    S_linereg = min(
        1.0,
        ldo_specs.line_regulation_max
        / max(dc_metrics.get("line_regulation", 1.0), eps)
    )

    pm = ac_metrics.get("phase_margin", 0.0)
    S_pm = min(1.0, max(0.0, pm) / ldo_specs.phase_margin_min)

    S_iq = min(
        1.0,
        ldo_specs.iq_max / max(dc_metrics.get("iq", 1.0), eps)
    )

    S_tran = min(
        1.0,
        ldo_specs.transient_deviation_max
        / max(tran_metrics.get("deviation", 1.0), eps)
    )

    R = (
        S_vout + S_drop + S_loadreg + S_linereg + S_pm + S_iq + S_tran
    ) / 7.0

    return float(R)


def ask_llm(
    iteration: int,
    current_params_text: str,
    dc_metrics: dict,
    ac_metrics: dict,
    tran_metrics: dict,
    dc_plot_path: Path,
    ac_plot_path: Path,
    tran_plot_path: Path,
) -> str:

    client = OpenAI(
        api_key=os.environ["DEEPSEEK_API_KEY"],
        base_url="https://api.deepseek.com",
        timeout=180.0,
        max_retries=3,
    )

    specs = read_file(SPECS_FILE)

    system = (
        "You are an expert analog IC designer specialising in CMOS linear "
        "regulators. Your job is to iteratively improve the design parameters "
        "of a PMOS-pass LDO implemented in the SKY130A process, based on "
        "simulation results. Be concise in your analysis — identify the key "
        "issues quickly and output the updated params_ldo.py directly."
    )

    reward = compute_composite_reward(dc_metrics, ac_metrics, tran_metrics)

    def flag(ok):
        return "PASS" if ok else "FAIL"

    metrics_summary = (
        f"### Simulation results (iteration {iteration})\n\n"
        f"| Metric | Value | Target | |\n"
        f"|---|---|---|---|\n"
        f"| Vout (no load) | {dc_metrics['vout_noload']*1e3:.2f} mV | 1200 mV | {flag(dc_metrics['vout_pass'])} |\n"
        f"| Vout (50 mA) | {dc_metrics['vout_fullload']*1e3:.2f} mV | 1200 mV | — |\n"
        f"| Dropout | {dc_metrics['dropout']*1e3:.1f} mV | < 200 mV | {flag(dc_metrics['dropout_pass'])} |\n"
        f"| Load regulation | {dc_metrics['load_regulation']*1e3:.3f} mV | < 10 mV | {flag(dc_metrics['load_regulation_pass'])} |\n"
        f"| Line regulation | {dc_metrics['line_regulation']*1e3:.3f} mV | < 10 mV | {flag(dc_metrics['line_regulation_pass'])} |\n"
        f"| Quiescent current | {dc_metrics['iq']*1e6:.2f} uA | < 100 uA | {flag(dc_metrics['iq_pass'])} |\n"
        f"| DC loop gain | {ac_metrics['dc_loop_gain']:.1f} dB | high | — |\n"
        f"| Unity-gain freq | {ac_metrics['ugf']/1e3:.2f} kHz | — | — |\n"
        f"| Phase margin (worst load) | {ac_metrics['phase_margin']:.2f} deg at {ac_metrics['phase_margin_worst_iload']*1e3:.0f} mA | >= 60 deg | {flag(ac_metrics['phase_margin_pass'])} |\n"
        f"| Undershoot | {tran_metrics['undershoot']*1e3:.2f} mV | < 50 mV | — |\n"
        f"| Overshoot | {tran_metrics['overshoot']*1e3:.2f} mV | < 50 mV | — |\n"
        f"| Worst deviation | {tran_metrics['deviation']*1e3:.2f} mV | < 50 mV | {flag(tran_metrics['deviation_pass'])} |\n"
        f"| Settling time | {tran_metrics['settling_time']*1e6:.3f} us | < 10 us | {flag(tran_metrics['settling_pass'])} |\n"
        f"| Power (full load) | {dc_metrics['power']*1e3:.2f} mW | < 100 mW | {flag(dc_metrics['power_pass'])} |\n"
        f"| Composite Reward R | {reward:.4f} | Maximize R -> 1.0 | — |\n"
    )

    user_text = f"""
## Iteration {iteration} / {N_ITERATIONS}

{metrics_summary}

Three plots are attached as images:
1. **DC transfer plot** — Vout versus Vin at 0 mA and 50 mA:
   - Does the output reach 1.2 V at 1.8 V input?
   - Where does regulation collapse (that sets the dropout voltage)?
   - How far apart are the two load curves (that is load regulation)?
2. **Loop-gain plot** — magnitude and phase at several load currents:
   - Is the worst-case phase margin at least 60 degrees?
   - Which load condition is worst, no load or full load?
   - Is the compensation zero placed usefully relative to the crossover?
3. **Load transient plot** — 1 mA to 50 mA step and back:
   - Is the undershoot and overshoot under 50 mV?
   - Does the output settle within 10 us, or does it ring?

## Design specs (from `specs_ldo.py`)
```python
{specs}
```

## Current `params_ldo.py`
```python
{current_params_text}
```

## Parameter constraints (SKY130A)
{bounds_table(ldo_bounds)}

Widths are in micrometres (the PDK runs with `.option scale=1.0u`).
`nf_pass` and `M_pass` must be integers: one pass-device instance is
`W_pass` wide with `nf_pass` fingers, and `M_pass` of those are placed
in parallel, so the total pass width is `W_pass * M_pass`.

## Design intuition
1. **Output voltage**: `Vout = Vref * (Rfb_top + Rfb_bot) / Rfb_bot`, with
   `Vref = 0.6 V`. Equal resistors give 1.2 V.
2. **Dropout**: set by the pass device on-resistance,
   `Rds_on ~ L_pass / (W_pass * M_pass * mu_p * Cox * Vov)`. More total
   width lowers dropout directly, at the cost of gate capacitance.
3. **Loop bandwidth**: the pass gate pole is at
   `1 / (2*pi * ro_amp * Cgate)`, and `Cgate` grows with total pass width.
   Raising `Ibias` lowers `ro_amp` and pushes that pole out.
4. **Compensation**: `Rc` and `Cc` form a left-half-plane zero at
   `1 / (2*pi*Rc*Cc)`. Place it near the gate pole to recover phase.
5. **Output pole**: `1 / (2*pi * Rload * Cout)` moves with load current, so
   phase margin must be checked at every load — the worst case is usually
   no load.
6. **Transient deviation**: roughly `I_step * t_response / Cout`. A larger
   `Cout` reduces deviation but slows the loop.
7. **Quiescent current**: `Ibias` plus the mirror ratios plus the divider
   current `Vout / (Rfb_top + Rfb_bot)`. Must stay under 100 uA.

## Instructions

You are optimizing the LDO over only {N_ITERATIONS} iterations.

For this iteration:
1. Analyze all three plots together.
2. Identify the most important problems (output accuracy, dropout,
   phase margin, transient deviation).
3. Choose concrete parameter changes that improve the design.
4. Prefer small, targeted changes rather than changing every parameter.
5. The SPICE simulation results are authoritative; the equations above are
   only approximate design intuition.
6. Respect ALL parameter constraints.
7. Trade stability against dropout explicitly: do not grow the pass device
   so far that the loop loses phase margin.
8. Aim to maximize the composite reward score R (target 1.0).

Output the complete updated `params_ldo.py` in exactly ONE ```python``` block.

Keep the exact same file structure, imports, dataclass, and field names.
Only change the numeric default values.
Do not add comments inside the dataclass.
"""

    print(
        f"[llm_optimizer_ldo] Iteration {iteration}: "
        f"sending DC + loop-gain + transient plots and metrics to DeepSeek…"
    )

    response = client.chat.completions.create(
        model="deepseek-flash",
        max_tokens=65536,
        messages=[
            {"role": "system", "content": system},
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": user_text,
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{encode_image(dc_plot_path)}",
                        },
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{encode_image(ac_plot_path)}",
                        },
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{encode_image(tran_plot_path)}",
                        },
                    },
                ],
            },
        ],
    )

    choice = response.choices[0]
    finish_reason = choice.finish_reason
    reply = choice.message.content or ""
    reasoning = getattr(choice.message, "reasoning_content", None) or ""

    print(
        f"\n── DeepSeek (iteration {iteration}) "
        f"[finish_reason={finish_reason}, "
        f"reasoning_tokens~={len(reasoning.split())}] ─"
    )

    if not reply:
        print(
            f"[llm_optimizer_ldo] WARNING: empty reply from DeepSeek! "
            f"full choice: {choice}"
        )
    else:
        print(reply)

    print("───────────────────────────────────────────────────────────────────────────\n")

    return reply


def evaluate(iteration: int, kwargs: dict, tag: str = None):
    """Run the three LDO analyses and return (metrics, plot paths)."""

    label = tag if tag is not None else f"iter_{iteration:02d}"

    dc_plot_path = PLOTS_DIR / f"{label}_dc.png"
    ac_plot_path = PLOTS_DIR / f"{label}_loopgain.png"
    tran_plot_path = PLOTS_DIR / f"{label}_transient.png"

    print("[llm_optimizer_ldo] Running ldo_dc_analysis()…")
    dc_metrics = ldo_dc_analysis(**kwargs, save_path=dc_plot_path)

    print("[llm_optimizer_ldo] Running ldo_stability_analysis()…")
    ac_metrics = ldo_stability_analysis(**kwargs, save_path=ac_plot_path)

    print("[llm_optimizer_ldo] Running ldo_load_transient()…")
    tran_metrics = ldo_load_transient(**kwargs, save_path=tran_plot_path)

    return (
        dc_metrics,
        ac_metrics,
        tran_metrics,
        dc_plot_path,
        ac_plot_path,
        tran_plot_path,
    )


def run(n_iterations: int = N_ITERATIONS):

    # Keep the budget quoted in the prompt equal to the real one.
    global N_ITERATIONS
    N_ITERATIONS = n_iterations

    PLOTS_DIR.mkdir(exist_ok=True)

    history = []
    last_good_text = read_file(PARAMS_FILE)

    for iteration in range(1, n_iterations + 1):

        print(f"\n{'='*60}")
        print(f"  LDO ITERATION {iteration} / {n_iterations}")
        print(f"{'='*60}\n")

        try:
            params = load_params()
            validate_params(params, ldo_bounds)

        except (ValueError, SyntaxError, ImportError, AttributeError) as exc:
            print(
                f"[llm_optimizer_ldo] WARNING: params rejected in iteration "
                f"{iteration} ({exc}). Rolling back to the last valid params.\n"
            )
            write_params(last_good_text)
            params = load_params()

        kwargs = params_kwargs(params)

        try:
            (
                dc_metrics,
                ac_metrics,
                tran_metrics,
                dc_plot_path,
                ac_plot_path,
                tran_plot_path,
            ) = evaluate(iteration, kwargs)

        except (RuntimeError, ValueError, IndexError) as exc:
            print(
                f"[llm_optimizer_ldo] WARNING: simulation failed in iteration "
                f"{iteration} ({exc}). Rolling back and continuing.\n"
            )
            write_params(last_good_text)
            continue

        reward = compute_composite_reward(
            dc_metrics,
            ac_metrics,
            tran_metrics
        )

        print(f"Composite Reward R = {reward:.4f}\n")

        params_text = read_file(PARAMS_FILE)

        (PLOTS_DIR / f"params_iter_{iteration:02d}.py").write_text(
            params_text
        )

        history.append({
            "iteration": iteration,
            "params": kwargs,
            "params_text": params_text,
            "dc": dc_metrics,
            "ac": ac_metrics,
            "tran": tran_metrics,
            "reward": reward,
        })

        last_good_text = params_text

        try:
            reply = ask_llm(
                iteration=iteration,
                current_params_text=params_text,
                dc_metrics=dc_metrics,
                ac_metrics=ac_metrics,
                tran_metrics=tran_metrics,
                dc_plot_path=dc_plot_path,
                ac_plot_path=ac_plot_path,
                tran_plot_path=tran_plot_path,
            )

        except APIError as exc:
            print(
                f"[llm_optimizer_ldo] WARNING: DeepSeek call "
                f"failed in iteration {iteration} "
                f"({type(exc).__name__}). Rolling back and "
                f"continuing.\n"
            )
            write_params(last_good_text)
            continue

        new_params = extract_code_block(reply)

        if new_params is None:
            print(
                f"[llm_optimizer_ldo] WARNING: no ```python block found in "
                f"iteration {iteration}. params_ldo.py unchanged, continuing "
                f"with current values.\n"
            )
            continue

        write_params(new_params)

    print("\n[llm_optimizer_ldo] All iterations complete.")
    print(f"Plots saved in : {PLOTS_DIR.resolve()}")
    print(f"Final params   : {PARAMS_FILE.resolve()}")

    return history


if __name__ == "__main__":

    start_time = time.perf_counter()
    run()
    total_time = time.perf_counter() - start_time

    print(f"\nTotal runtime: {total_time:.2f} s")
    print(
        f"Average time per iteration: "
        f"{total_time / N_ITERATIONS:.2f} s"
    )
