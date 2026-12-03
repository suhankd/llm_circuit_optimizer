"""
llm_optimizer_ro.py  –  DeepSeek feedback loop for five-stage ring
oscillator sizing.

Same loop as llm_optimizer.py, with the ring-oscillator analyses in
place of the CTLE ones:
  1. Run ro_transient_analysis() -> waveform plot + frequency, power,
                                    startup time, stage delay
  2. Send plot + metrics + current params to DeepSeek (vision API)
  3. Parse the returned params_ro.py code block and overwrite it
  4. Reload params for the next iteration

ro_pvt_analysis() is 45 ngspice runs, so it is not run every iteration:
main.py runs it once before and once after the loop.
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

from evaluation.specs_ro import ro_specs, ro_bounds
from evaluation.validate import validate_params

from simulation.ro_transient_analysis import ro_transient_analysis

PARAMS_FILE  = Path("evaluation/params_ro.py")
SPECS_FILE   = Path("evaluation/specs_ro.py")
PLOTS_DIR    = Path("ro_plots")
N_ITERATIONS = 20

PARAM_NAMES = ("Wn", "Wp", "L", "Cload")


def read_file(path: Path) -> str:
    return path.read_text()


def write_params(new_content: str):
    PARAMS_FILE.write_text(new_content)
    print("[llm_optimizer_ro] params_ro.py updated.\n")


def extract_code_block(text: str) -> str | None:
    match = re.search(r"```python\s*(.*?)```", text, re.DOTALL)
    return match.group(1).strip() if match else None


def load_params():
    import sys

    if "evaluation.params_ro" in sys.modules:
        del sys.modules["evaluation.params_ro"]

    from evaluation.params_ro import ROParams
    return ROParams()


def params_kwargs(params) -> dict:
    return {name: getattr(params, name) for name in PARAM_NAMES}


def encode_image(path: Path) -> str:
    return base64.standard_b64encode(path.read_bytes()).decode("utf-8")


def bounds_table(bounds: dict) -> str:
    rows = ["| Parameter | Min | Max |", "|---|---|---|"]
    for name, (lo, hi) in bounds.items():
        rows.append(f"| {name} | {lo:g} | {hi:g} |")
    return "\n".join(rows)


def compute_composite_reward(tran_metrics: dict) -> float:
    """
    Composite reward R in [0, 1] for the ring oscillator:
      R = 1/3 * [ S_freq + S_power + S_startup ]
    multiplied by a hard oscillation gate.

    S_freq is a two-sided accuracy term, so the optimiser cannot buy a
    better power score by drifting off the target frequency.
    """
    eps = 1e-18

    if not tran_metrics.get("oscillating", False):
        return 0.0

    error = tran_metrics.get("frequency_error", 1.0)

    S_freq = max(
        0.0,
        1.0 - error / ro_specs.frequency_error_max
    )

    S_power = min(
        1.0,
        ro_specs.power_max / max(tran_metrics.get("power", 1.0), eps)
    )

    startup = tran_metrics.get("startup_time", float("inf"))

    S_startup = (
        min(1.0, ro_specs.startup_time_max / max(startup, eps))
        if startup == startup and startup != float("inf") else 0.0
    )

    R = (S_freq + S_power + S_startup) / 3.0

    return float(R)


def ask_llm(
    iteration: int,
    current_params_text: str,
    tran_metrics: dict,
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
        "You are an expert digital and mixed-signal IC designer specialising "
        "in CMOS ring oscillators. Your job is to iteratively improve the "
        "design parameters of a five-stage ring oscillator implemented in the "
        "SKY130A process, based on simulation results. Be concise in your "
        "analysis — identify the key issues quickly and output the updated "
        "params_ro.py directly."
    )

    reward = compute_composite_reward(tran_metrics)

    def flag(ok):
        return "PASS" if ok else "FAIL"

    metrics_summary = (
        f"### Simulation results (iteration {iteration})\n\n"
        f"| Metric | Value | Target | |\n"
        f"|---|---|---|---|\n"
        f"| Oscillating | {'YES' if tran_metrics['oscillating'] else 'NO'} | YES | {flag(tran_metrics['oscillating'])} |\n"
        f"| Oscillation frequency | {tran_metrics['frequency']/1e6:.3f} MHz | 500 MHz | — |\n"
        f"| Frequency error | {tran_metrics['frequency_error']*100:.2f} % | < 5 % | {flag(tran_metrics['frequency_pass'])} |\n"
        f"| Average stage delay | {tran_metrics['stage_delay']*1e12:.1f} ps | 200 ps for 500 MHz | — |\n"
        f"| Average power | {tran_metrics['power']*1e6:.2f} uW | < 1000 uW | {flag(tran_metrics['power_pass'])} |\n"
        f"| Startup time | {tran_metrics['startup_time']*1e9:.3f} ns | < 10 ns | {flag(tran_metrics['startup_pass'])} |\n"
        f"| Composite Reward R | {reward:.4f} | Maximize R -> 1.0 | — |\n"
    )

    user_text = f"""
## Iteration {iteration} / {N_ITERATIONS}

{metrics_summary}

One plot is attached as an image:
1. **Transient waveform** — out5 and out1 over the simulated window:
   - Is the ring oscillating at all, or stuck at a DC level?
   - Does the waveform reach full swing rail to rail, or is it attenuated
     (too much load capacitance for the drive strength)?
   - How many cycles does it take to reach steady amplitude (startup)?
   - Is the period consistent, or still growing?

## Design specs (from `specs_ro.py`)
```python
{specs}
```

## Current `params_ro.py`
```python
{current_params_text}
```

## Parameter constraints (SKY130A)
{bounds_table(ro_bounds)}

Widths are in micrometres (the PDK runs with `.option scale=1.0u`).
The ring is fixed at {ro_specs.n_stages} stages and the supply at
{ro_specs.vdd_nominal} V; neither is a design variable.

## Design intuition
1. **Frequency**: `f = 1 / (2 * N * t_stage)` with `N = 5`, so 500 MHz
   needs a 200 ps average stage delay.
2. **Stage delay**: `t_stage ~ C_total * Vdd / (2 * I_drive)`, where
   `C_total = Cload + the self-loading of the inverter`. So **more Cload
   or less width both slow the ring down**, and a minimum-size sky130
   inverter ring runs far above 500 MHz on its own.
3. **Power**: dynamic power is `N * C_total * Vdd^2 * f`. At a fixed
   target frequency, power is therefore roughly proportional to
   `C_total` — the cheapest way to hit 500 MHz is the *smallest* total
   capacitance that still gives a 200 ps stage delay, which means
   slowing the ring with long `L` and small `Wn`/`Wp` rather than with a
   large `Cload`.
4. **Long channel versus load capacitance**: raising `L` lowers drive
   current quadratically-ish while adding little capacitance, so it buys
   delay far more cheaply than `Cload` does. Prefer `L` first, then trim
   with `Cload`.
5. **Widths barely change the frequency.** Measured on this netlist: the
   stage load is dominated by the *self-loading* of the next inverter, which
   scales with width just as the drive current does. Halving `Wn`/`Wp` at
   L = 0.25 um moved the frequency only from 640 to 706 MHz but cut power
   from 30 to 16 uW. So **shrink the widths to save power and set the
   frequency with `L`.**
6. **PMOS/NMOS ratio**: `Wp / Wn` around 2 balances rise and fall delay.
   A badly skewed ratio gives an asymmetric duty cycle and wastes power.
7. **Measured frequency against L** (Wn = 1 um, Wp = 2 um, Cload = 0):
   L = 0.15 um gives 1883 MHz, 0.20 um gives 997 MHz, 0.25 um gives
   640 MHz, 0.30 um gives 442 MHz. Frequency goes roughly as 1/L^2, so
   interpolate on that law to pick L.
8. **Startup**: a ring with very low drive and a heavy load takes many
   cycles to reach full amplitude. If startup exceeds 10 ns, the ring is
   too weakly driven.
9. **Do not shrink below the bins**: minimum sky130 width is 0.42 um.

## Instructions

You are optimizing the ring oscillator over only {N_ITERATIONS} iterations.

The objective is to **minimize power while holding the frequency at
500 MHz within 5 %**. Do not drift off frequency to save power: the
frequency term in the reward is two-sided.

For this iteration:
1. Analyze the waveform plot.
2. If the frequency is off target, correct it first — with `L` and the
   widths in preference to `Cload`, since `Cload` costs power directly.
3. Once the frequency is in spec, reduce total capacitance to cut power
   while compensating the delay with channel length.
4. Prefer small, targeted changes rather than changing every parameter.
5. The SPICE simulation results are authoritative; the equations above are
   only approximate design intuition.
6. Respect ALL parameter constraints.
7. Keep the waveform at full swing: an attenuated waveform means the
   stages cannot drive their load and the frequency reading is unreliable.
8. Aim to maximize the composite reward score R (target 1.0).

Output the complete updated `params_ro.py` in exactly ONE ```python``` block.

Keep the exact same file structure, imports, dataclass, and field names.
Only change the numeric default values.
Do not add comments inside the dataclass.
"""

    print(
        f"[llm_optimizer_ro] Iteration {iteration}: "
        f"sending waveform plot and metrics to DeepSeek…"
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
            f"[llm_optimizer_ro] WARNING: empty reply from DeepSeek! "
            f"full choice: {choice}"
        )
    else:
        print(reply)

    print("───────────────────────────────────────────────────────────────────────────\n")

    return reply


def evaluate(iteration: int, kwargs: dict, tag: str = None):
    """Run the ring-oscillator transient analysis."""

    label = tag if tag is not None else f"iter_{iteration:02d}"

    tran_plot_path = PLOTS_DIR / f"{label}_waveform.png"

    print("[llm_optimizer_ro] Running ro_transient_analysis()…")
    tran_metrics = ro_transient_analysis(**kwargs, save_path=tran_plot_path)

    return tran_metrics, tran_plot_path


def run(n_iterations: int = N_ITERATIONS):

    # Keep the budget quoted in the prompt equal to the real one.
    global N_ITERATIONS
    N_ITERATIONS = n_iterations

    PLOTS_DIR.mkdir(exist_ok=True)

    history = []
    last_good_text = read_file(PARAMS_FILE)

    for iteration in range(1, n_iterations + 1):

        print(f"\n{'='*60}")
        print(f"  RING OSCILLATOR ITERATION {iteration} / {n_iterations}")
        print(f"{'='*60}\n")

        try:
            params = load_params()
            validate_params(params, ro_bounds)

        except (ValueError, SyntaxError, ImportError, AttributeError) as exc:
            print(
                f"[llm_optimizer_ro] WARNING: params rejected in iteration "
                f"{iteration} ({exc}). Rolling back to the last valid params.\n"
            )
            write_params(last_good_text)
            params = load_params()

        kwargs = params_kwargs(params)

        try:
            tran_metrics, tran_plot_path = evaluate(iteration, kwargs)

        except (RuntimeError, ValueError, IndexError, KeyError) as exc:
            print(
                f"[llm_optimizer_ro] WARNING: simulation failed in iteration "
                f"{iteration} ({exc}). Rolling back and continuing.\n"
            )
            write_params(last_good_text)
            continue

        reward = compute_composite_reward(tran_metrics)

        print(f"Composite Reward R = {reward:.4f}\n")

        params_text = read_file(PARAMS_FILE)

        (PLOTS_DIR / f"params_iter_{iteration:02d}.py").write_text(
            params_text
        )

        history.append({
            "iteration": iteration,
            "params": kwargs,
            "params_text": params_text,
            "tran": tran_metrics,
            "reward": reward,
        })

        last_good_text = params_text

        try:
            reply = ask_llm(
                iteration=iteration,
                current_params_text=params_text,
                tran_metrics=tran_metrics,
                tran_plot_path=tran_plot_path,
            )

        except APIError as exc:
            print(
                f"[llm_optimizer_ro] WARNING: DeepSeek call "
                f"failed in iteration {iteration} "
                f"({type(exc).__name__}). Rolling back and "
                f"continuing.\n"
            )
            write_params(last_good_text)
            continue

        new_params = extract_code_block(reply)

        if new_params is None:
            print(
                f"[llm_optimizer_ro] WARNING: no ```python block found in "
                f"iteration {iteration}. params_ro.py unchanged, continuing "
                f"with current values.\n"
            )
            continue

        write_params(new_params)

    print("\n[llm_optimizer_ro] All iterations complete.")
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
