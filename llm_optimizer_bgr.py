"""
llm_optimizer_bgr.py  –  DeepSeek feedback loop for bandgap-reference sizing.

Same loop as llm_optimizer.py, with the BGR analyses in place of the
CTLE ones:
  1. Run bgr_dc_analysis()      -> line plot + Vref/line regulation/Iq
  2. Run bgr_temp_analysis()    -> temperature sweep plot + TC in ppm/degC
  3. Run bgr_psrr_analysis()    -> PSRR at 100 Hz
  4. Run bgr_output_noise()     -> integrated output noise
  5. Run bgr_startup_analysis() -> startup plot + startup time
  6. Send plots + metrics + current params to DeepSeek (vision API)
  7. Parse the returned params_bgr.py code block and overwrite it
  8. Reload params for the next iteration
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

from evaluation.specs_bgr import bgr_specs, bgr_bounds
from evaluation.validate import validate_params

from simulation.bgr_dc_analysis import bgr_dc_analysis
from simulation.bgr_temp_analysis import bgr_temp_analysis
from simulation.bgr_psrr_analysis import bgr_psrr_analysis
from simulation.bgr_noise_analysis import bgr_output_noise
from simulation.bgr_startup_analysis import bgr_startup_analysis

PARAMS_FILE  = Path("evaluation/params_bgr.py")
SPECS_FILE   = Path("evaluation/specs_bgr.py")
PLOTS_DIR    = Path("bgr_plots")
N_ITERATIONS = 20

PARAM_NAMES = (
    "W_mir", "L_mir", "W_in", "L_in",
    "W_load", "L_load", "W_tail", "L_tail",
    "Ibias", "R1", "R2", "R3", "N_pnp", "Cc", "Cref",
)


def read_file(path: Path) -> str:
    return path.read_text()


def write_params(new_content: str):
    PARAMS_FILE.write_text(new_content)
    print("[llm_optimizer_bgr] params_bgr.py updated.\n")


def extract_code_block(text: str) -> str | None:
    match = re.search(r"```python\s*(.*?)```", text, re.DOTALL)
    return match.group(1).strip() if match else None


def load_params():
    import sys

    if "evaluation.params_bgr" in sys.modules:
        del sys.modules["evaluation.params_bgr"]

    from evaluation.params_bgr import BGRParams
    return BGRParams()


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
    temp_metrics: dict,
    psrr_metrics: dict,
    noise_rms: float,
    startup_metrics: dict
) -> float:
    """
    Composite reward R in [0, 1] for the BGR:
      R = 1/6 * [ S_vref + S_tc + S_linereg + S_psrr + S_noise + S_iq ]
    multiplied by a hard startup gate, because a reference that does not
    start is worthless whatever its other numbers look like.
    """
    eps = 1e-18

    vref_err = dc_metrics.get("vref_error", 1.0)
    S_vref = max(0.0, 1.0 - vref_err / (0.05 * bgr_specs.vref_target))

    S_tc = min(
        1.0,
        bgr_specs.tc_max / max(temp_metrics.get("tc_ppm", 1e9), eps)
    )

    S_linereg = min(
        1.0,
        bgr_specs.line_regulation_max
        / max(dc_metrics.get("line_regulation", 1.0), eps)
    )

    psrr = psrr_metrics.get("psrr_at_100hz", 0.0)
    S_psrr = min(1.0, max(0.0, psrr) / bgr_specs.psrr_min_db)

    S_noise = min(
        1.0,
        bgr_specs.noise_max / max(noise_rms, eps)
    )

    S_iq = min(
        1.0,
        bgr_specs.iq_max / max(dc_metrics.get("iq", 1.0), eps)
    )

    gate = 1.0 if startup_metrics.get("started", False) else 0.0

    R = gate * (
        S_vref + S_tc + S_linereg + S_psrr + S_noise + S_iq
    ) / 6.0

    return float(R)


def ask_llm(
    iteration: int,
    current_params_text: str,
    dc_metrics: dict,
    temp_metrics: dict,
    psrr_metrics: dict,
    noise_rms: float,
    startup_metrics: dict,
    dc_plot_path: Path,
    temp_plot_path: Path,
    startup_plot_path: Path,
) -> str:

    client = OpenAI(
        api_key=os.environ["DEEPSEEK_API_KEY"],
        base_url="https://api.deepseek.com",
        timeout=180.0,
        max_retries=3,
    )

    specs = read_file(SPECS_FILE)

    system = (
        "You are an expert analog IC designer specialising in CMOS voltage "
        "references. Your job is to iteratively improve the design parameters "
        "of a current-mode bandgap reference implemented in the SKY130A "
        "process, based on simulation results. Be concise in your analysis — "
        "identify the key issues quickly and output the updated params_bgr.py "
        "directly."
    )

    reward = compute_composite_reward(
        dc_metrics,
        temp_metrics,
        psrr_metrics,
        noise_rms,
        startup_metrics
    )

    def flag(ok):
        return "PASS" if ok else "FAIL"

    metrics_summary = (
        f"### Simulation results (iteration {iteration})\n\n"
        f"| Metric | Value | Target | |\n"
        f"|---|---|---|---|\n"
        f"| Vref @ 1.8 V | {dc_metrics['vref']*1e3:.3f} mV | 1200 mV | {flag(dc_metrics['vref_pass'])} |\n"
        f"| Vref max over temp | {temp_metrics['vref_max']*1e3:.3f} mV | — | — |\n"
        f"| Vref min over temp | {temp_metrics['vref_min']*1e3:.3f} mV | — | — |\n"
        f"| Temperature coefficient | {temp_metrics['tc_ppm']:.2f} ppm/degC | < 50 ppm/degC | {flag(temp_metrics['tc_pass'])} |\n"
        f"| Line regulation | {dc_metrics['line_regulation']*1e3:.4f} mV/V | < 1 mV/V | {flag(dc_metrics['line_regulation_pass'])} |\n"
        f"| PSRR @ 100 Hz | {psrr_metrics['psrr_at_100hz']:.2f} dB | > 40 dB | {flag(psrr_metrics['psrr_pass'])} |\n"
        f"| Output noise | {noise_rms*1e6:.2f} uV RMS | < 100 uV RMS | {flag(noise_rms <= bgr_specs.noise_max)} |\n"
        f"| Quiescent current | {dc_metrics['iq']*1e6:.3f} uA | < 100 uA | {flag(dc_metrics['iq_pass'])} |\n"
        f"| Power | {dc_metrics['power']*1e6:.2f} uW | < 200 uW | {flag(dc_metrics['power_pass'])} |\n"
        f"| Amp residual offset | {dc_metrics['amp_offset']*1e3:.4f} mV | ~0 mV | — |\n"
        f"| Startup | {'OK' if startup_metrics['started'] else 'FAILED TO START'} | reliable | {flag(startup_metrics['startup_pass'])} |\n"
        f"| Startup time | {startup_metrics['startup_time']*1e6:.2f} us | < 200 us | — |\n"
        f"| Composite Reward R | {reward:.4f} | Maximize R -> 1.0 | — |\n"
    )

    user_text = f"""
## Iteration {iteration} / {N_ITERATIONS}

{metrics_summary}

Three plots are attached as images:
1. **Line response plot** — Vref versus supply voltage:
   - Is Vref at 1.2 V for a 1.8 V supply?
   - How flat is the curve (that is line regulation)?
   - Does the reference drop out at low supply?
2. **Temperature sweep plot** — Vref from -40 to 125 degC:
   - Is the curve the expected shallow parabola, or monotonic?
   - A monotonically falling curve means too much CTAT (R2 too small
     relative to R1); a rising curve means too much PTAT.
   - The curvature peak should sit near the middle of the range.
3. **Startup plot** — Vref while the supply ramps up:
   - Does the reference reach 1.2 V at all?
   - How long does it take to settle?

## Design specs (from `specs_bgr.py`)
```python
{specs}
```

## Current `params_bgr.py`
```python
{current_params_text}
```

## Parameter constraints (SKY130A)
{bounds_table(bgr_bounds)}

Widths are in micrometres (the PDK runs with `.option scale=1.0u`).
`N_pnp` is the integer emitter-area ratio of the sky130 substrate PNPs.

## Design intuition
1. **Branch current**: `I = Vbe/R2 + VT*ln(N_pnp)/R1`, where `Vbe ~ 0.7 V`
   and `VT ~ 26 mV` at room temperature. The first term is CTAT, the
   second is PTAT.
2. **Output voltage**: `Vref = R3 * I`. Scale `R3` to move Vref without
   changing the temperature behaviour.
3. **Temperature coefficient**: zero TC needs
   `(1/R2) * dVbe/dT + (1/R1) * ln(N_pnp) * dVT/dT = 0`, with
   `dVbe/dT ~ -1.7 mV/degC` and `dVT/dT ~ +0.0862 mV/degC`. So the
   **ratio R2/R1** sets TC and `R3` sets the output level — tune them
   separately.
4. **Larger N_pnp** increases the PTAT slope for the same R1, which lets
   R1 be larger and the branch current smaller.
5. **Line regulation and PSRR** improve with amplifier gain: longer
   `L_mir` and `L_load`, and larger `W_in`.
6. **Output noise** is dominated by the resistors and the amplifier
   input pair. Larger `W_in * L_in` reduces flicker noise; `Cref`
   filters the output.
7. **Quiescent current**: three mirror branches at `I` each, plus the
   amplifier tail set by `Ibias`. Must stay under 100 uA.
8. **Stability**: `Cc` on the amplifier output node is the dominant pole.
   If the startup plot rings or oscillates, increase `Cc`.

## Instructions

You are optimizing the bandgap reference over only {N_ITERATIONS} iterations.

For this iteration:
1. Analyze all three plots together.
2. Identify the most important problems (output level, TC curvature,
   line regulation, startup).
3. Fix TC with the R2/R1 ratio and the output level with R3 — do not
   confuse the two.
4. Prefer small, targeted changes rather than changing every parameter.
5. The SPICE simulation results are authoritative; the equations above are
   only approximate design intuition.
6. Respect ALL parameter constraints.
7. Never trade away reliable startup for a better TC.
8. Aim to maximize the composite reward score R (target 1.0).

Output the complete updated `params_bgr.py` in exactly ONE ```python``` block.

Keep the exact same file structure, imports, dataclass, and field names.
Only change the numeric default values.
Do not add comments inside the dataclass.
"""

    print(
        f"[llm_optimizer_bgr] Iteration {iteration}: "
        f"sending line + temperature + startup plots and metrics to DeepSeek…"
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
                            "url": f"data:image/png;base64,{encode_image(temp_plot_path)}",
                        },
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{encode_image(startup_plot_path)}",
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
            f"[llm_optimizer_bgr] WARNING: empty reply from DeepSeek! "
            f"full choice: {choice}"
        )
    else:
        print(reply)

    print("───────────────────────────────────────────────────────────────────────────\n")

    return reply


def evaluate(iteration: int, kwargs: dict, tag: str = None):
    """Run the five BGR analyses and return (metrics, plot paths)."""

    label = tag if tag is not None else f"iter_{iteration:02d}"

    dc_plot_path = PLOTS_DIR / f"{label}_line.png"
    temp_plot_path = PLOTS_DIR / f"{label}_temp.png"
    psrr_plot_path = PLOTS_DIR / f"{label}_psrr.png"
    startup_plot_path = PLOTS_DIR / f"{label}_startup.png"

    print("[llm_optimizer_bgr] Running bgr_dc_analysis()…")
    dc_metrics = bgr_dc_analysis(**kwargs, save_path=dc_plot_path)

    print("[llm_optimizer_bgr] Running bgr_temp_analysis()…")
    temp_metrics = bgr_temp_analysis(**kwargs, save_path=temp_plot_path)

    print("[llm_optimizer_bgr] Running bgr_psrr_analysis()…")
    psrr_metrics = bgr_psrr_analysis(**kwargs, save_path=psrr_plot_path)

    print("[llm_optimizer_bgr] Running bgr_output_noise()…")
    noise_rms = bgr_output_noise(**kwargs)

    print("[llm_optimizer_bgr] Running bgr_startup_analysis()…")
    startup_metrics = bgr_startup_analysis(
        **kwargs,
        save_path=startup_plot_path
    )

    return (
        dc_metrics,
        temp_metrics,
        psrr_metrics,
        noise_rms,
        startup_metrics,
        dc_plot_path,
        temp_plot_path,
        startup_plot_path,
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
        print(f"  BGR ITERATION {iteration} / {n_iterations}")
        print(f"{'='*60}\n")

        try:
            params = load_params()
            validate_params(params, bgr_bounds)

        except (ValueError, SyntaxError, ImportError, AttributeError) as exc:
            print(
                f"[llm_optimizer_bgr] WARNING: params rejected in iteration "
                f"{iteration} ({exc}). Rolling back to the last valid params.\n"
            )
            write_params(last_good_text)
            params = load_params()

        kwargs = params_kwargs(params)

        try:
            (
                dc_metrics,
                temp_metrics,
                psrr_metrics,
                noise_rms,
                startup_metrics,
                dc_plot_path,
                temp_plot_path,
                startup_plot_path,
            ) = evaluate(iteration, kwargs)

        except (RuntimeError, ValueError, IndexError, KeyError) as exc:
            print(
                f"[llm_optimizer_bgr] WARNING: simulation failed in iteration "
                f"{iteration} ({exc}). Rolling back and continuing.\n"
            )
            write_params(last_good_text)
            continue

        reward = compute_composite_reward(
            dc_metrics,
            temp_metrics,
            psrr_metrics,
            noise_rms,
            startup_metrics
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
            "temp": temp_metrics,
            "psrr": psrr_metrics,
            "noise": noise_rms,
            "startup": startup_metrics,
            "reward": reward,
        })

        last_good_text = params_text

        try:
            reply = ask_llm(
                iteration=iteration,
                current_params_text=params_text,
                dc_metrics=dc_metrics,
                temp_metrics=temp_metrics,
                psrr_metrics=psrr_metrics,
                noise_rms=noise_rms,
                startup_metrics=startup_metrics,
                dc_plot_path=dc_plot_path,
                temp_plot_path=temp_plot_path,
                startup_plot_path=startup_plot_path,
            )

        except APIError as exc:
            print(
                f"[llm_optimizer_bgr] WARNING: DeepSeek call "
                f"failed in iteration {iteration} "
                f"({type(exc).__name__}). Rolling back and "
                f"continuing.\n"
            )
            write_params(last_good_text)
            continue

        new_params = extract_code_block(reply)

        if new_params is None:
            print(
                f"[llm_optimizer_bgr] WARNING: no ```python block found in "
                f"iteration {iteration}. params_bgr.py unchanged, continuing "
                f"with current values.\n"
            )
            continue

        write_params(new_params)

    print("\n[llm_optimizer_bgr] All iterations complete.")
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
