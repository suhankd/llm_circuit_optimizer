"""
llm_optimizer_comparator.py  –  DeepSeek feedback loop for StrongARM
comparator sizing.

Same loop as llm_optimizer.py, with the comparator analyses in place of
the CTLE ones:
  1. Run comparator_both_polarities()        -> transient plot + delay,
                                                reset time, power, energy
  2. Run comparator_offset_analysis()        -> decision-boundary plot +
                                                systematic offset
  3. Run comparator_input_referred_noise()   -> integrated input noise
  4. Send plots + metrics + current params to DeepSeek (vision API)
  5. Parse the returned params_comparator.py code block and overwrite it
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

from evaluation.specs_comparator import (
    comparator_specs,
    comparator_bounds,
)
from evaluation.validate import validate_params

from simulation.comparator_transient_analysis import (
    comparator_both_polarities,
)
from simulation.comparator_offset_analysis import (
    comparator_offset_analysis,
)
from simulation.comparator_noise_analysis import (
    comparator_input_referred_noise,
)

PARAMS_FILE  = Path("evaluation/params_comparator.py")
SPECS_FILE   = Path("evaluation/specs_comparator.py")
PLOTS_DIR    = Path("comparator_plots")
N_ITERATIONS = 20

PARAM_NAMES = (
    "W_clk", "L_clk", "W_in", "L_in",
    "W_nl", "L_nl", "W_pl", "L_pl",
    "W_pre", "L_pre", "W_prex", "Cload",
)


def read_file(path: Path) -> str:
    return path.read_text()


def write_params(new_content: str):
    PARAMS_FILE.write_text(new_content)
    print("[llm_optimizer_comparator] params_comparator.py updated.\n")


def extract_code_block(text: str) -> str | None:
    match = re.search(r"```python\s*(.*?)```", text, re.DOTALL)
    return match.group(1).strip() if match else None


def load_params():
    import sys

    if "evaluation.params_comparator" in sys.modules:
        del sys.modules["evaluation.params_comparator"]

    from evaluation.params_comparator import ComparatorParams
    return ComparatorParams()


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
    tran_metrics: dict,
    offset_metrics: dict,
    noise_rms: float
) -> float:
    """
    Composite reward R in [0, 1] for the comparator:
      R = 1/5 * [ S_delay + S_reset + S_offset + S_noise + S_power ]
    multiplied by a hard correctness gate: a comparator that resolves the
    wrong way scores zero whatever its delay looks like.
    """
    eps = 1e-18

    delay = tran_metrics.get("delay", float("inf"))

    S_delay = (
        min(1.0, comparator_specs.delay_max / max(delay, eps))
        if delay == delay and delay != float("inf") else 0.0
    )

    reset = tran_metrics.get("reset_time", float("inf"))

    S_reset = (
        min(1.0, comparator_specs.reset_time_max / max(reset, eps))
        if reset == reset and reset != float("inf") else 0.0
    )

    offset = abs(offset_metrics.get("offset", 1.0))

    S_offset = min(
        1.0,
        comparator_specs.offset_max / max(offset, eps)
    )

    S_noise = min(
        1.0,
        comparator_specs.noise_max / max(noise_rms, eps)
    )

    S_power = min(
        1.0,
        comparator_specs.power_max
        / max(tran_metrics.get("power", 1.0), eps)
    )

    gate = 1.0 if tran_metrics.get("correct", False) else 0.0

    R = gate * (
        S_delay + S_reset + S_offset + S_noise + S_power
    ) / 5.0

    return float(R)


def ask_llm(
    iteration: int,
    current_params_text: str,
    tran_metrics: dict,
    offset_metrics: dict,
    noise_rms: float,
    tran_plot_path: Path,
    offset_plot_path: Path,
) -> str:

    client = OpenAI(
        api_key=os.environ["DEEPSEEK_API_KEY"],
        base_url="https://api.deepseek.com",
        timeout=180.0,
        max_retries=3,
    )

    specs = read_file(SPECS_FILE)

    system = (
        "You are an expert analog and mixed-signal IC designer specialising "
        "in clocked regenerative comparators. Your job is to iteratively "
        "improve the design parameters of a StrongARM latch comparator "
        "implemented in the SKY130A process, based on simulation results. "
        "Be concise in your analysis — identify the key issues quickly and "
        "output the updated params_comparator.py directly."
    )

    reward = compute_composite_reward(
        tran_metrics,
        offset_metrics,
        noise_rms
    )

    def flag(ok):
        return "PASS" if ok else "FAIL"

    pos = tran_metrics["positive"]
    neg = tran_metrics["negative"]

    metrics_summary = (
        f"### Simulation results (iteration {iteration})\n\n"
        f"| Metric | Value | Target | |\n"
        f"|---|---|---|---|\n"
        f"| Delay (+10 mV) | {pos['delay']*1e12:.1f} ps | < 500 ps | — |\n"
        f"| Delay (-10 mV) | {neg['delay']*1e12:.1f} ps | < 500 ps | — |\n"
        f"| Delay (worst) | {tran_metrics['delay']*1e12:.1f} ps | < 500 ps | {flag(tran_metrics['delay_pass'])} |\n"
        f"| Reset time (worst) | {tran_metrics['reset_time']*1e12:.1f} ps | < 500 ps | {flag(tran_metrics['reset_pass'])} |\n"
        f"| Input-referred offset | {offset_metrics['offset']*1e3:.4f} mV | < 10 mV | {flag(offset_metrics['offset_pass'])} |\n"
        f"| Input-referred noise | {noise_rms*1e3:.4f} mV RMS | < 1 mV RMS | {flag(noise_rms <= comparator_specs.noise_max)} |\n"
        f"| Average power | {tran_metrics['power']*1e6:.3f} uW | < 100 uW | {flag(tran_metrics['power_pass'])} |\n"
        f"| Energy per comparison | {tran_metrics['energy']*1e15:.3f} fJ | < 200 fJ | {flag(tran_metrics['energy_pass'])} |\n"
        f"| Resolves both polarities | {'YES' if tran_metrics['correct'] else 'NO'} | YES | {flag(tran_metrics['correct'])} |\n"
        f"| Composite Reward R | {reward:.4f} | Maximize R -> 1.0 | — |\n"
    )

    user_text = f"""
## Iteration {iteration} / {N_ITERATIONS}

{metrics_summary}

Two plots are attached as images:
1. **Transient plot** — outp, outn and the clock over several 500 MHz
   cycles with a +10 mV input differential:
   - Do the outputs precharge fully to the rail while the clock is low?
   - How long after the clock edge does the differential output reach
     half the supply (that is the propagation delay)?
   - Does the latch fully separate, or do the outputs sit at an
     intermediate level (failure to regenerate)?
   - Do the outputs reset in time before the next evaluate phase?
2. **Decision-boundary plot** — the bisection search for the input
   differential at which the decision flips:
   - The flip point is the systematic input-referred offset.
   - A large offset usually means asymmetric loading between the two
     halves of the latch.

## Design specs (from `specs_comparator.py`)
```python
{specs}
```

## Current `params_comparator.py`
```python
{current_params_text}
```

## Parameter constraints (SKY130A)
{bounds_table(comparator_bounds)}

Widths are in micrometres (the PDK runs with `.option scale=1.0u`).
Supply is {comparator_specs.vdd_nominal} V and the common-mode input is
{comparator_specs.vcm} V, so the tail, input and latch NMOS devices are
stacked in a tight headroom budget.

## Design intuition
1. **Propagation delay** has two parts: an integration phase, roughly
   `Cx * Vthresh / (gm_in * Vin_diff)`, and a regeneration phase,
   `(Cout/gm_latch) * ln(Vdd / Vin_at_latch)`. Wider `W_in` raises `gm_in`
   and shortens integration; wider `W_nl`/`W_pl` shortens regeneration.
2. **Tail device**: `W_clk` sets the total discharge current. Too small
   starves the input pair; too large collapses the headroom and pushes
   the input pair out of saturation.
3. **Reset time**: set by `W_pre` (and `W_prex` on the integrating nodes)
   charging `Cload` plus the latch self-capacitance back to the rail.
   Larger precharge devices reset faster but add capacitance that slows
   regeneration.
4. **Energy per comparison**: roughly `C_total * Vdd^2`. Every width
   increase costs energy, so only widen what the delay actually needs.
5. **Input-referred noise** of a StrongARM latch scales as
   `sqrt(2*k*T*gamma / Cx)`, where `Cx` is the capacitance at the
   integrating nodes dp/dn. More `W_in` raises `Cx` and lowers noise.
6. **Offset** is systematic here (matched netlist, no Monte Carlo), so it
   comes from asymmetry in loading and in the latch connection. It should
   be very small; a large value points at a sizing mistake rather than a
   mismatch effect.
7. **Length**: keep `L` near minimum for speed. Longer channels only help
   if the integrating nodes need more capacitance for noise.

## Instructions

You are optimizing the comparator over only {N_ITERATIONS} iterations.

For this iteration:
1. Analyze both plots together.
2. Identify the most important problems (delay, reset, correct
   resolution, energy).
3. Choose concrete parameter changes that improve the design.
4. Prefer small, targeted changes rather than changing every parameter.
5. The SPICE simulation results are authoritative; the equations above are
   only approximate design intuition.
6. Respect ALL parameter constraints.
7. Correct resolution at both input polarities comes first: if the
   comparator does not resolve, fix that before tuning delay or energy.
8. Aim to maximize the composite reward score R (target 1.0).

Output the complete updated `params_comparator.py` in exactly ONE ```python``` block.

Keep the exact same file structure, imports, dataclass, and field names.
Only change the numeric default values.
Do not add comments inside the dataclass.
"""

    print(
        f"[llm_optimizer_comparator] Iteration {iteration}: "
        f"sending transient + offset plots and metrics to DeepSeek…"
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
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{encode_image(offset_plot_path)}",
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
            f"[llm_optimizer_comparator] WARNING: empty reply from DeepSeek! "
            f"full choice: {choice}"
        )
    else:
        print(reply)

    print("───────────────────────────────────────────────────────────────────────────\n")

    return reply


def evaluate(iteration: int, kwargs: dict, tag: str = None):
    """Run the three comparator analyses and return (metrics, plot paths)."""

    label = tag if tag is not None else f"iter_{iteration:02d}"

    tran_plot_path = PLOTS_DIR / f"{label}_transient.png"
    offset_plot_path = PLOTS_DIR / f"{label}_offset.png"

    print("[llm_optimizer_comparator] Running comparator_both_polarities()…")
    tran_metrics = comparator_both_polarities(
        **kwargs,
        save_path=tran_plot_path
    )

    print("[llm_optimizer_comparator] Running comparator_offset_analysis()…")
    offset_metrics = comparator_offset_analysis(
        **kwargs,
        save_path=offset_plot_path
    )

    print(
        "[llm_optimizer_comparator] Running "
        "comparator_input_referred_noise()…"
    )
    noise_rms = comparator_input_referred_noise(**kwargs)

    return (
        tran_metrics,
        offset_metrics,
        noise_rms,
        tran_plot_path,
        offset_plot_path,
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
        print(f"  COMPARATOR ITERATION {iteration} / {n_iterations}")
        print(f"{'='*60}\n")

        try:
            params = load_params()
            validate_params(params, comparator_bounds)

        except (ValueError, SyntaxError, ImportError, AttributeError) as exc:
            print(
                f"[llm_optimizer_comparator] WARNING: params rejected in "
                f"iteration {iteration} ({exc}). Rolling back to the last "
                f"valid params.\n"
            )
            write_params(last_good_text)
            params = load_params()

        kwargs = params_kwargs(params)

        try:
            (
                tran_metrics,
                offset_metrics,
                noise_rms,
                tran_plot_path,
                offset_plot_path,
            ) = evaluate(iteration, kwargs)

        except (RuntimeError, ValueError, IndexError, KeyError) as exc:
            print(
                f"[llm_optimizer_comparator] WARNING: simulation failed in "
                f"iteration {iteration} ({exc}). Rolling back and continuing.\n"
            )
            write_params(last_good_text)
            continue

        reward = compute_composite_reward(
            tran_metrics,
            offset_metrics,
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
            "tran": tran_metrics,
            "offset": offset_metrics,
            "noise": noise_rms,
            "reward": reward,
        })

        last_good_text = params_text

        try:
            reply = ask_llm(
                iteration=iteration,
                current_params_text=params_text,
                tran_metrics=tran_metrics,
                offset_metrics=offset_metrics,
                noise_rms=noise_rms,
                tran_plot_path=tran_plot_path,
                offset_plot_path=offset_plot_path,
            )

        except APIError as exc:
            print(
                f"[llm_optimizer_comparator] WARNING: DeepSeek call "
                f"failed in iteration {iteration} "
                f"({type(exc).__name__}). Rolling back and "
                f"continuing.\n"
            )
            write_params(last_good_text)
            continue

        new_params = extract_code_block(reply)

        if new_params is None:
            print(
                f"[llm_optimizer_comparator] WARNING: no ```python block "
                f"found in iteration {iteration}. params_comparator.py "
                f"unchanged, continuing with current values.\n"
            )
            continue

        write_params(new_params)

    print("\n[llm_optimizer_comparator] All iterations complete.")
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
