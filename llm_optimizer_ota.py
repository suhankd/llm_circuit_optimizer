"""
llm_optimizer_ota.py  –  DeepSeek feedback loop for two-stage OTA sizing.

Same loop as llm_optimizer.py, with the OTA analyses in place of the
CTLE ones:
  1. Run ota_frequency_response()   -> Bode plot + gain/UGB/phase margin
  2. Run ota_transient_analysis()   -> step plot + slew rate/settling
  3. Run ota_dc_analysis()          -> buffer transfer plot + swing/power
  4. Run ota_input_referred_noise() -> integrated input noise
  5. Send plots + metrics + current params to DeepSeek (vision API)
  6. Parse the returned params_ota.py code block and overwrite it
  7. Reload params for the next iteration
"""

import os
import re
import base64
import importlib
from pathlib import Path

import time

from openai import OpenAI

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

from evaluation.specs_ota import ota_specs, ota_bounds
from evaluation.validate import validate_params

from simulation.ota_frequency_response import ota_frequency_response
from simulation.ota_transient_analysis import ota_transient_analysis
from simulation.ota_dc_analysis import ota_dc_analysis
from simulation.ota_noise_analysis import ota_input_referred_noise

PARAMS_FILE  = Path("evaluation/params_ota.py")
SPECS_FILE   = Path("evaluation/specs_ota.py")
PLOTS_DIR    = Path("ota_plots")
N_ITERATIONS = 20

PARAM_NAMES = (
    "W_in", "L_in", "W_mir", "L_mir",
    "W_tail", "L_tail", "W_bias", "L_bias",
    "W_2nd", "L_2nd", "W_cs", "L_cs",
    "Ibias", "Cc", "Rz",
)


def read_file(path: Path) -> str:
    return path.read_text()


def write_params(new_content: str):
    PARAMS_FILE.write_text(new_content)
    print("[llm_optimizer_ota] params_ota.py updated.\n")


def extract_code_block(text: str) -> str | None:
    match = re.search(r"```python\s*(.*?)```", text, re.DOTALL)
    return match.group(1).strip() if match else None


def load_params():
    import sys

    if "evaluation.params_ota" in sys.modules:
        del sys.modules["evaluation.params_ota"]

    from evaluation.params_ota import OTAParams
    return OTAParams()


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
    freq_metrics: dict,
    tran_metrics: dict,
    dc_metrics: dict,
    noise_rms: float
) -> float:
    """
    Composite reward R in [0, 1] for the OTA:
      R = 1/8 * [ S_gain + S_ugb + S_pm + S_sr
                  + S_ts + S_noise + S_swing + S_power ]
    Each term saturates at 1 once the corresponding spec is met.
    """
    eps = 1e-18

    S_gain = min(
        1.0,
        max(0.0, freq_metrics.get("dc_gain", 0.0))
        / ota_specs.dc_gain_min_db
    )

    S_ugb = min(
        1.0,
        freq_metrics.get("ugb", 0.0) / ota_specs.ugb_min
    )

    S_pm = min(
        1.0,
        max(0.0, freq_metrics.get("phase_margin", 0.0))
        / ota_specs.phase_margin_min
    )

    S_sr = min(
        1.0,
        tran_metrics.get("slew_rate", 0.0) / ota_specs.slew_rate_min
    )

    S_ts = min(
        1.0,
        ota_specs.settling_time_max
        / max(tran_metrics.get("settling_time", 1.0), eps)
    )

    S_noise = min(
        1.0,
        ota_specs.noise_max / max(noise_rms, eps)
    )

    S_swing = min(
        1.0,
        dc_metrics.get("output_swing", 0.0) / ota_specs.output_swing_min
    )

    S_power = min(
        1.0,
        ota_specs.power_max / max(dc_metrics.get("power", 1.0), eps)
    )

    R = (
        S_gain + S_ugb + S_pm + S_sr
        + S_ts + S_noise + S_swing + S_power
    ) / 8.0

    return float(R)


def ask_llm(
    iteration: int,
    current_params_text: str,
    freq_metrics: dict,
    tran_metrics: dict,
    dc_metrics: dict,
    noise_rms: float,
    freq_plot_path: Path,
    tran_plot_path: Path,
    dc_plot_path: Path,
) -> str:

    client = OpenAI(
        api_key=os.environ["DEEPSEEK_API_KEY"],
        base_url="https://api.deepseek.com",
    )

    specs = read_file(SPECS_FILE)

    system = (
        "You are an expert analog IC designer specialising in CMOS "
        "operational transconductance amplifiers. Your job is to iteratively "
        "improve the design parameters of a two-stage Miller-compensated OTA "
        "implemented in the SKY130A process, based on simulation results. "
        "Be concise in your analysis — identify the key issues quickly and "
        "output the updated params_ota.py directly."
    )

    reward = compute_composite_reward(
        freq_metrics,
        tran_metrics,
        dc_metrics,
        noise_rms
    )

    def flag(ok):
        return "PASS" if ok else "FAIL"

    metrics_summary = (
        f"### Simulation results (iteration {iteration})\n\n"
        f"| Metric | Value | Target | |\n"
        f"|---|---|---|---|\n"
        f"| DC gain | {freq_metrics['dc_gain']:.2f} dB | >= 60 dB | {flag(freq_metrics['dc_gain_pass'])} |\n"
        f"| Unity-gain bandwidth | {freq_metrics['ugb']/1e6:.3f} MHz | >= 20 MHz | {flag(freq_metrics['ugb_pass'])} |\n"
        f"| Phase margin | {freq_metrics['phase_margin']:.2f} deg | >= 60 deg | {flag(freq_metrics['phase_margin_pass'])} |\n"
        f"| Open-loop f3dB | {freq_metrics['f3db']/1e3:.2f} kHz | — | — |\n"
        f"| Slew rate (worst) | {tran_metrics['slew_rate']/1e6:.3f} V/us | >= 10 V/us | {flag(tran_metrics['slew_rate_pass'])} |\n"
        f"| Settling time | {tran_metrics['settling_time']*1e9:.2f} ns | < 100 ns | {flag(tran_metrics['settling_pass'])} |\n"
        f"| Input-referred noise | {noise_rms*1e6:.2f} uV RMS | < 100 uV RMS | {flag(noise_rms <= ota_specs.noise_max)} |\n"
        f"| Output swing | {dc_metrics['output_swing']:.4f} Vpp | >= 0.8 Vpp | {flag(dc_metrics['swing_pass'])} |\n"
        f"| Power | {dc_metrics['power']*1e6:.2f} uW | < 1000 uW | {flag(dc_metrics['power_pass'])} |\n"
        f"| Supply current | {dc_metrics['isupply']*1e6:.2f} uA | — | — |\n"
        f"| Composite Reward R | {reward:.4f} | Maximize R -> 1.0 | — |\n"
    )

    user_text = f"""
## Iteration {iteration} / {N_ITERATIONS}

{metrics_summary}

Three plots are attached as images:
1. **Open-loop Bode plot** — magnitude and phase:
   - Is the DC gain at least 60 dB?
   - Where does the magnitude cross 0 dB (that is the UGB)?
   - What is the phase at that crossing (phase margin)?
   - Is there a second pole pulling the phase down before crossover, or a
     zero helping it back up?
2. **Unity-gain step response** — 0.6 V to 1.2 V step and back:
   - Is the slope limited by slewing (a straight ramp) or by settling?
   - Does the output ring (too little phase margin) or creep (too little
     bandwidth)?
3. **Buffer DC transfer** — output versus input over the whole rail:
   - Where does the buffer stop tracking (that sets output swing)?

## Design specs (from `specs_ota.py`)
```python
{specs}
```

## Current `params_ota.py`
```python
{current_params_text}
```

## Parameter constraints (SKY130A)
{bounds_table(ota_bounds)}

Widths are in micrometres (the PDK runs with `.option scale=1.0u`).
The load capacitance is fixed at {ota_specs.cload*1e12:.1f} pF by the
testbench and is not a design variable.

## Design intuition
1. **DC gain**: `A0 = gm1 * ro1 * gm6 * ro2`. Longer `L_in`, `L_mir`,
   `L_2nd` and `L_cs` raise output resistance and therefore gain, at the
   cost of area and bandwidth.
2. **Unity-gain bandwidth**: `UGB = gm1 / (2*pi*Cc)`. Raise `Ibias` or
   `W_in` to raise `gm1`; lower `Cc` to raise UGB.
3. **Phase margin**: the second pole sits at `gm6 / (2*pi*CL)`. For
   60 degrees it must be roughly 2.2x the UGB, so `gm6` must grow with
   `gm1/Cc`. Increase `W_2nd` or the second-stage current (`W_cs`).
4. **Nulling resistor**: `Rz = 1/gm6` cancels the right-half-plane zero
   that Miller compensation creates. If the phase dips just past
   crossover, tune `Rz` towards `1/gm6`.
5. **Slew rate**: `SR = I_tail / Cc`, with `I_tail` set by
   `Ibias * W_tail/W_bias`. Lower `Cc` or more tail current both help,
   but `Cc` also sets UGB and phase margin.
6. **Input-referred noise**: dominated by the input pair,
   `~ 8kT/(3*gm1)` thermal plus flicker inversely proportional to
   `W_in*L_in`. Bigger input devices are quieter.
7. **Output swing**: limited by the second-stage devices staying in
   saturation. Shorter `L_2nd`/`L_cs` and wider devices lower their
   saturation voltage and widen the swing.
8. **Power**: `P = Vdd * (Ibias + I_tail + I_stage2)`, where the stage
   currents follow the mirror ratios `W_tail/W_bias` and `W_cs/W_bias`.

## Instructions

You are optimizing the OTA over only {N_ITERATIONS} iterations.

For this iteration:
1. Analyze all three plots together.
2. Identify the most important problems (gain, bandwidth, phase margin,
   slew rate, swing).
3. Choose concrete parameter changes that improve the design.
4. Prefer small, targeted changes rather than changing every parameter.
5. The SPICE simulation results are authoritative; the equations above are
   only approximate design intuition.
6. Respect ALL parameter constraints.
7. Treat the gain / bandwidth / phase-margin / power trade-off explicitly:
   note which one you are spending to buy another.
8. Aim to maximize the composite reward score R (target 1.0).

Output the complete updated `params_ota.py` in exactly ONE ```python``` block.

Keep the exact same file structure, imports, dataclass, and field names.
Only change the numeric default values.
Do not add comments inside the dataclass.
"""

    print(
        f"[llm_optimizer_ota] Iteration {iteration}: "
        f"sending Bode + step + buffer plots and metrics to DeepSeek…"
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
                            "url": f"data:image/png;base64,{encode_image(freq_plot_path)}",
                        },
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{encode_image(tran_plot_path)}",
                        },
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{encode_image(dc_plot_path)}",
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
            f"[llm_optimizer_ota] WARNING: empty reply from DeepSeek! "
            f"full choice: {choice}"
        )
    else:
        print(reply)

    print("───────────────────────────────────────────────────────────────────────────\n")

    return reply


def evaluate(iteration: int, kwargs: dict, tag: str = None):
    """Run the four OTA analyses and return (metrics, plot paths)."""

    label = tag if tag is not None else f"iter_{iteration:02d}"

    freq_plot_path = PLOTS_DIR / f"{label}_bode.png"
    tran_plot_path = PLOTS_DIR / f"{label}_step.png"
    dc_plot_path = PLOTS_DIR / f"{label}_buffer.png"

    print("[llm_optimizer_ota] Running ota_frequency_response()…")
    freq_metrics = ota_frequency_response(**kwargs, save_path=freq_plot_path)

    print("[llm_optimizer_ota] Running ota_transient_analysis()…")
    tran_metrics = ota_transient_analysis(**kwargs, save_path=tran_plot_path)

    print("[llm_optimizer_ota] Running ota_dc_analysis()…")
    dc_metrics = ota_dc_analysis(**kwargs, save_path=dc_plot_path)

    print("[llm_optimizer_ota] Running ota_input_referred_noise()…")
    noise_rms = ota_input_referred_noise(**kwargs)

    return (
        freq_metrics,
        tran_metrics,
        dc_metrics,
        noise_rms,
        freq_plot_path,
        tran_plot_path,
        dc_plot_path,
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
        print(f"  OTA ITERATION {iteration} / {n_iterations}")
        print(f"{'='*60}\n")

        try:
            params = load_params()
            validate_params(params, ota_bounds)

        except (ValueError, SyntaxError, ImportError, AttributeError) as exc:
            print(
                f"[llm_optimizer_ota] WARNING: params rejected in iteration "
                f"{iteration} ({exc}). Rolling back to the last valid params.\n"
            )
            write_params(last_good_text)
            params = load_params()

        kwargs = params_kwargs(params)

        try:
            (
                freq_metrics,
                tran_metrics,
                dc_metrics,
                noise_rms,
                freq_plot_path,
                tran_plot_path,
                dc_plot_path,
            ) = evaluate(iteration, kwargs)

        except (RuntimeError, ValueError, IndexError, KeyError) as exc:
            print(
                f"[llm_optimizer_ota] WARNING: simulation failed in iteration "
                f"{iteration} ({exc}). Rolling back and continuing.\n"
            )
            write_params(last_good_text)
            continue

        reward = compute_composite_reward(
            freq_metrics,
            tran_metrics,
            dc_metrics,
            noise_rms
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
            "freq": freq_metrics,
            "tran": tran_metrics,
            "dc": dc_metrics,
            "noise": noise_rms,
            "reward": reward,
        })

        last_good_text = params_text

        reply = ask_llm(
            iteration=iteration,
            current_params_text=params_text,
            freq_metrics=freq_metrics,
            tran_metrics=tran_metrics,
            dc_metrics=dc_metrics,
            noise_rms=noise_rms,
            freq_plot_path=freq_plot_path,
            tran_plot_path=tran_plot_path,
            dc_plot_path=dc_plot_path,
        )

        new_params = extract_code_block(reply)

        if new_params is None:
            print(
                f"[llm_optimizer_ota] WARNING: no ```python block found in "
                f"iteration {iteration}. params_ota.py unchanged, continuing "
                f"with current values.\n"
            )
            continue

        write_params(new_params)

    print("\n[llm_optimizer_ota] All iterations complete.")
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
