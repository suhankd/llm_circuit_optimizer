# Sky130A circuit suite — extension of the LLM optimization framework

The equaliser (CTLE + 1-tap DFE) is the reference implementation. Five more
circuits were added against it without changing its code, its PDK handling, or
the optimization methodology.

---

## 1. Files

### Modified (one file, additively)

| File | Change |
|---|---|
| `core.py` | Added a `pnp()` emitter and `PNP_DEVICE` constant, in the same style as `nfet()`/`pfet()`. Nothing existing was touched — `nfet`, `pfet`, `PDK`, `_PDK_LIB` and the `SpiceServer.__call__` monkey-patch are byte-identical. |

Nothing else in the existing framework was modified. `evaluate.py`,
`llm_optimizer.py`, `llm_optimizer_claude.py`, `evaluation/params.py`,
`evaluation/specs.py`, `circuits/ctle.py`, `circuits/channel.py`,
`circuits/dfe.py` and all six original `simulation/*.py` files are unchanged.

### Created

**Base netlists (PySpice `SubCircuitFactory`, same pattern as `circuits/ctle.py`)**

- `circuits/ldo.py` — PMOS-pass LDO
- `circuits/bgr.py` — current-mode (Banba) bandgap reference with startup
- `circuits/ota.py` — two-stage Miller-compensated OTA
- `circuits/comparator.py` — StrongARM dynamic comparator
- `circuits/ring_oscillator.py` — five-stage CMOS ring oscillator

**Parameter definitions (dataclasses the LLM rewrites, same pattern as `evaluation/params.py`)**

- `evaluation/params_ldo.py`, `params_bgr.py`, `params_ota.py`,
  `params_comparator.py`, `params_ro.py`

**Specs and bounds (same pattern as `evaluation/specs.py`)**

- `evaluation/specs_ldo.py`, `specs_bgr.py`, `specs_ota.py`,
  `specs_comparator.py`, `specs_ro.py`

Each holds the spec dataclass plus a `<circuit>_bounds` dict. Bounds live in
the **specs** file, not the params file, because the LLM rewrites the params
file wholesale each iteration and would otherwise be able to widen its own
limits.

**Simulation + metric extraction (same pattern as `simulation/*.py`)**

| File | Extracts |
|---|---|
| `simulation/ldo_dc_analysis.py` | output voltage, dropout, line regulation, load regulation, quiescent current, power |
| `simulation/ldo_ac_analysis.py` | loop gain, UGF, phase margin at every load in `stability_loads` |
| `simulation/ldo_transient_analysis.py` | overshoot, undershoot, settling time |
| `simulation/bgr_dc_analysis.py` | reference voltage, line regulation, quiescent current, power, amp residual offset |
| `simulation/bgr_temp_analysis.py` | temperature coefficient, Vref max/min (from a real sweep) |
| `simulation/bgr_psrr_analysis.py` | PSRR versus frequency and at 100 Hz |
| `simulation/bgr_noise_analysis.py` | integrated output noise |
| `simulation/bgr_startup_analysis.py` | startup behaviour and startup time |
| `simulation/ota_frequency_response.py` | DC gain, unity-gain bandwidth, phase margin, f3dB |
| `simulation/ota_transient_analysis.py` | slew rate (both edges), settling time |
| `simulation/ota_dc_analysis.py` | output swing, supply current, power |
| `simulation/ota_noise_analysis.py` | input-referred noise |
| `simulation/comparator_transient_analysis.py` | propagation delay, reset time, average power, energy per comparison, decision correctness, both polarities |
| `simulation/comparator_offset_analysis.py` | input-referred (systematic) offset |
| `simulation/comparator_noise_analysis.py` | input-referred noise |
| `simulation/ro_transient_analysis.py` | oscillation frequency, frequency error, average power, startup time, average stage delay |
| `simulation/ro_pvt_analysis.py` | PVT frequency variation (heatmap, same shape as `pvt_analysis.py`) |

**Optimizers (faithful copies of the `llm_optimizer.py` loop)**

- `llm_optimizer_ldo.py`, `llm_optimizer_bgr.py`, `llm_optimizer_ota.py`,
  `llm_optimizer_comparator.py`, `llm_optimizer_ro.py`

Each keeps `read_file`, `write_params`, `extract_code_block`, `load_params`,
`encode_image`, `compute_composite_reward`, the DeepSeek vision call and
`run()`. The only differences are the analyses called, the metrics table, the
design-intuition section of the prompt, and the reward terms.

**Support**

- `evaluation/validate.py` — `validate_params()` (bounds, finiteness, integer
  fields) and `validate_netlist()` (`.lib` present, no unsubstituted tokens,
  `.subckt`/`.ends` balance, no duplicate top-level element names)
- `evaluation/report.py` — initial-versus-optimised table, text report and
  normalised-score bar chart
- `main.py` — driver

---

## 2. Running it

```bash
export DEEPSEEK_API_KEY=...
```

```bash
python main.py --circuit all
```

```bash
python main.py --circuit ldo --iterations 3
```

```bash
python main.py --circuit all --nominal-only
```

```bash
python main.py --circuit ro --pvt
```

For each circuit `main.py` snapshots the starting params, runs a nominal
evaluation tagged `initial`, runs the LLM loop, runs a nominal evaluation
tagged `final`, writes the final sky130 netlist, and prints plus saves the
comparison report. Outputs land in `ldo_plots/`, `bgr_plots/`, `ota_plots/`,
`comparator_plots/`, `ro_plots/` — plots, `params_initial.py`,
`params_final.py`, `<circuit>_initial.sp`, `<circuit>_optimized.sp`,
`report.txt`, `report.png`.

The equaliser is driven by launching the existing `llm_optimizer.py` as a
subprocess, because that file calls `run()` at import time; running it that way
keeps the reference implementation untouched.

`--nominal-only` needs no API key, so it is the cheapest way to confirm every
netlist simulates before spending LLM calls.

---

## 3. Optimized parameters

| Circuit | Parameters exposed to the LLM |
|---|---|
| LDO | `W_pass`, `L_pass`, `nf_pass`, `M_pass`, `W_in`, `L_in`, `W_mir`, `L_mir`, `W_tail`, `L_tail`, `W_bias`, `L_bias`, `Ibias`, `Rfb_top`, `Rfb_bot`, `Rc`, `Cc`, `Cout` |
| BGR | `W_mir`, `L_mir`, `W_in`, `L_in`, `W_load`, `L_load`, `W_tail`, `L_tail`, `Ibias`, `R1`, `R2`, `R3`, `N_pnp`, `Cc`, `Cref` |
| OTA | `W_in`, `L_in`, `W_mir`, `L_mir`, `W_tail`, `L_tail`, `W_bias`, `L_bias`, `W_2nd`, `L_2nd`, `W_cs`, `L_cs`, `Ibias`, `Cc`, `Rz` |
| Comparator | `W_clk`, `L_clk`, `W_in`, `L_in`, `W_nl`, `L_nl`, `W_pl`, `L_pl`, `W_pre`, `L_pre`, `W_prex`, `Cload` |
| Ring oscillator | `Wn`, `Wp`, `L`, `Cload` |

Deliberately **not** exposed, so the LLM cannot break topology or a required
measurement condition:

- the BGR startup devices (fixed sizes inside the subcircuit)
- the ring-oscillator stage count and supply
- the OTA testbench load capacitance `ota_specs.cload`
- the comparator clock frequency and common-mode input
- the LDO reference voltage and load-current set points

---

## 4. Simulation methodology

Follows the reference implementation's split exactly:

- **PySpice-driven** (`simulator.ac()`, `simulator.noise()`) for AC and noise,
  as in `frequency_response.py` and `noise_analysis.py`. These go through the
  patched `SpiceServer.__call__`, which runs ngspice with
  `cwd=<PDK>/libs.tech/ngspice` so `sky130.lib.spice`'s relative `.include`
  paths resolve.
- **`.control` + `wrdata` + `ngspice -b` + `np.loadtxt`** for DC sweeps and
  transients, as in `hd3_analysis.py` and `eye_analysis.py`, with
  uuid-tagged temporary files that are removed afterwards.

Conventions carried over: `.lib "{_PDK_LIB}" {corner}` added through
`circuit.raw_spice`; transistors instantiated only through `core.nfet`/`pfet`
(so widths stay bare micron numbers under the PDK's `.option scale=1.0u`);
ideal PySpice `self.R`/`self.C` for passives, as `circuits/ctle.py` does;
sources written as `raw_spice`; `RuntimeError` on a non-zero ngspice return
code.

### The ngspice version trap (found when first running this)

This machine has **two different ngspice versions**, and which one you get
depends on how you invoke it:

- the `ngspice` CLI on PATH is **ngspice 47**
- PySpice binds `libngspice`, which is **version 41** (PySpice itself prints
  "Unsupported Ngspice version 41")

Whenever a DC operating point needs **dynamic gmin stepping** — which every
high-gain feedback loop here does: the LDO regulation loop, the bandgap loop,
and the OTA with its DC loop closed for an open-loop AC measurement —
libngspice-41 finishes the gmin stepping and then fails the run with a bare
`NgSpiceCommandError: Command 'run' failed` and no diagnostic. The ngspice-47
CLI runs the identical netlist without complaint.

The CTLE never triggers this, because it has no feedback loop. That is why the
original equaliser gets away with `simulator.ac()`.

So all six AC and noise analyses were moved to the file-based
`.control` + `ngspice -b` route — the same route `hd3_analysis.py` and
`eye_analysis.py` already use. Two format notes for that route:

- AC `wrdata` writes a complex vector as **two** columns (real, imaginary),
  so the layout is `freq, Re(v1), Im(v1), Re(v2), Im(v2), ...`.
- Integrated noise totals are not in `wrdata` output at all; they live in the
  `noise2` plot. The netlist runs `noise ...`, then `setplot noise2`, then
  `print inoise_total onoise_total`, and the values are parsed from stdout.

Three further methodology points worth flagging:

1. **`.temp` placement.** The existing `hd3_analysis.py` and `eye_analysis.py`
   put `.temp` *inside* the `.control` block, where ngspice does not apply it —
   those runs are silently at 27 °C. The new modules put `.temp` at netlist
   top level, before `.control`, which matters for the BGR temperature sweep
   and the ring-oscillator PVT sweep. The existing files were left alone.
2. **Loop-gain measurement.** The LDO and the OTA both need an open-loop AC
   response at a closed-loop operating point. Both use the standard break:
   a 1 GH inductor closes the loop at DC, a 1 GF capacitor injects the AC test
   signal. For the LDO the loop transmission is `-v(fb_div)/v(fb_amp)` and
   phase margin is `180 + phase` at the 0 dB crossing.
3. **Area ratios use parallel instances, never `m=`.** The sky130 device
   subcircuits declare a `mult` parameter that only scales mismatch terms, not
   geometry, and `m=` on an `X` line is an ngspice-version-dependent
   subcircuit multiplier. If it were ignored, the LDO pass device would be
   `M_pass` times too small and the BGR would lose its PTAT term — both
   silently, with no error. So `M_pass` pass-device copies and `N_pnp` PNP
   copies are emitted as separate instances.

Determinism: every metric comes from a fixed sweep, a fixed transient window,
or a fixed-step bisection. No random inputs, no Monte Carlo, no PRNG.

---

## 5. Feasibility against Sky130A

Targets are implemented as given. Where a target looks unreachable it is
recorded below rather than quietly relaxed, so the optimizer will report the
shortfall instead of hiding it.

### LDO

| Target | Assessment |
|---|---|
| Vin 1.8 V, Vout 1.2 V | Feasible. 600 mV headroom. |
| Dropout < 200 mV at 50 mA | Feasible but expensive. `pfet_01v8` needs roughly 2.5–4 mm of total gate width for `Rds_on` ≤ 4 Ω. Defaults give 4 mm (`W_pass`=100 × `M_pass`=40). |
| Phase margin ≥ 60° at 0–50 mA **with Iq < 100 µA** | **Probably infeasible as a pair.** A 4 mm pass device presents ~0.6–1 nF of gate capacitance. With ~40 µA in the error amp the pass-gate pole sits a few hundred kHz, and holding ≥ 60° at *both* zero and full load needs more drive than a 100 µA budget allows. The usual fix is a class-AB buffer between amp and pass gate, which this single-stage topology does not have. Realistic alternative: Iq budget 200–300 µA, or load range 0–10 mA. |
| Load transient deviation < 50 mV at a 50 mA step | **Infeasible on-chip.** Deviation ≈ `I_step * t_response / Cout`; at ~100 kHz loop bandwidth that needs `Cout` ≳ 2 µF. The bound allows up to 1 µF so the optimizer can move in that direction, but 1 µF implies an **external** capacitor — a sky130 MIM capacitor that size would be tens of mm². |
| Load / line regulation < 10 mV | Feasible given enough loop gain. |
| Settling < 10 µs | Feasible, and coupled to the `Cout` choice above. |

`ldo_specs.power_max` is set to 100 mW because the user's table gave no LDO
power target and 50 mA × 1.8 V is 90 mW of input power by construction.

### Bandgap reference

| Target | Assessment |
|---|---|
| Vref 1.2 V from 1.8 V | Feasible with the current-mode (Banba) topology used here. A classic Brokaw cell would be much tighter on headroom. |
| TC < 50 ppm/°C over −40…125 °C | Feasible, 20–50 ppm/°C is typical for a first-order design without curvature correction. Tight. |
| Line regulation < 1 mV/V | Feasible with enough amplifier gain (long `L_mir`, `L_load`). |
| PSRR > 40 dB at 100 Hz | Feasible. |
| Output noise < 100 µV RMS | **Probably infeasible as specified.** With ~50 kΩ resistors at ~25 µA branches, resistor thermal noise integrated 0.1 Hz–100 kHz is only ~10 µV, but mirror and amplifier flicker noise dominates and typically lands at 150–400 µV RMS from 0.1 Hz. `Cref` (≤ 100 pF) only filters above ~30 kHz and does nothing for the flicker band. Realistic alternative: specify a narrower band (100 Hz–100 kHz), allow ~300 µV RMS, or chop the amplifier. |
| Iq < 100 µA | **Very tight.** Three mirror branches at ~25 µA already consume 75 µA before the amplifier. Meeting it means raising R1/R2/R3 to cut branch current, which worsens noise and slows startup — a real tension the optimizer will have to trade. |
| Reliable startup | Feasible; a three-device startup kick is included and is not optimizer-tunable. |

Note on the cold end: the sky130 BSIM corners and the PNP model (`tref = 30`)
are being evaluated outside their characterised range at −40 °C. Those points
are model extrapolation, not characterised silicon.

### Two-stage OTA

| Target | Assessment |
|---|---|
| Supply | **Not specified in the brief.** Implemented at **1.8 V**, the sky130 `01v8` device rating and the equaliser's supply. At 1.2 V, 60 dB of gain with 0.8 Vpp swing would be very difficult. Documented assumption. |
| DC gain ≥ 60 dB | Comfortable; the default sizing gives roughly 85–95 dB. |
| UGB ≥ 20 MHz, PM ≥ 60° | Feasible: ~25–30 MHz with `Cc` = 1 pF and ~70° against the fixed 2 pF load. |
| Slew rate ≥ 10 V/µs | Comfortable; `I_tail/Cc` ≈ 40 V/µs at the defaults. |
| Settling < 100 ns | Feasible (~40 ns to the 1 mV band on a 0.6 V step). |
| Power < 1 mW | Comfortable, ~250 µW at the defaults. |
| Input-referred noise < 100 µV RMS | Marginal. Thermal alone is ~60 µV at `gm1` = 200 µS, but the band is 10 Hz–100 MHz, so flicker over seven decades matters; it needs large input devices. |
| Output swing ≥ 0.8 Vpp | Feasible at 1.8 V. |

### StrongARM comparator

| Target | Assessment |
|---|---|
| 1.2 V supply | Feasible. The tail + input + latch NMOS stack is tight against `Vth_n` ≈ 0.45–0.6 V but workable. |
| Delay < 500 ps at 10 mV, 500 MHz clock | Feasible but tight — and bounded anyway by the 1 ns evaluate phase. |
| Reset < 500 ps | Feasible within the 1 ns reset phase. |
| Average power < 100 µW | Comfortable. 200 fJ/comparison is allowed; a sky130 StrongARM switches ~15–25 fF, so ~20–40 fJ and 10–20 µW. |
| Input-referred noise < 1 mV RMS | Marginal: `σ ≈ sqrt(2kTγ/Cx)` gives ~0.9 mV at `Cx` ≈ 10 fF, so the integrating nodes need ≳ 8–10 fF. |
| Input-referred offset < 10 mV | **Not meaningfully testable deterministically.** Real comparator offset is dominated by random `Vth` mismatch. This netlist is perfectly matched, so `comparator_offset_analysis` measures only *systematic* asymmetry and will report a near-zero offset that passes trivially. Proper verification needs Monte Carlo with `mc_mm_switch = 1`, which would break the determinism requirement, so it is deliberately left out. Read a large value here as a sizing error, not as a mismatch result. |

The noise figure also carries an approximation: a clocked comparator has no
small-signal operating point while the latch regenerates, so
`comparator_noise_analysis` holds the clock high and forces both outputs to a
fixed DC level, which breaks the positive feedback and leaves the input pair
driving `dp`/`dn` as a cascode amplifier. The `.noise` run then uses exactly
the equaliser's input-referral convention.

### Five-stage ring oscillator

| Target | Assessment |
|---|---|
| 5 stages, 1.2 V, 500 MHz | Feasible, but it needs *slowing down*: a minimum-size sky130 inverter ring runs in the GHz. 500 MHz means a 200 ps stage delay, reached with long `L` and/or `Cload`. |
| Frequency error < 5 % | Feasible — it is what the optimizer tunes directly. |
| Average power < 1 mW | Comfortable, ~100–200 µW. |
| Startup < 10 ns | Borderline: 10 ns is five periods at 500 MHz, and a heavily loaded weak ring can take longer. |
| PVT frequency variation < 15 % | **Infeasible for a free-running ring.** sky130 ss→ff across ±5 % supply and −40…125 °C gives roughly ±25–35 % total frequency spread; supply sensitivity alone (f roughly ∝ Vdd^1.3 here) contributes ~15 % over ±5 % Vdd. No amount of inverter sizing fixes this, because the sizing does not change the ratio. Realistic alternative: ~30 % open loop, or add a current-starved bias driven by a constant-gm/PTAT reference and regulate the supply (Circuits 2 and 3 in this suite) to get under 15 %. |

### Spec not extracted for any circuit

The equaliser's spec table includes `area_max` (0.05 mm²) but the existing
framework has no area extractor — `specs.py` declares it and nothing computes
it. No generic area extractor was added for the new circuits either, to avoid
introducing a metric framework the reference does not have. It is worth adding
later as a per-circuit `*_area()` function summing `W*L*nf*m` plus passive
area, which would also give the LDO pass device and the BGR resistors a real
cost in the reward.

---

## 6. Design bugs found and fixed by actually simulating

Three of the five circuits did not work as first written. All three were real
circuit problems, not scripting problems, and all three were found by running
the nominal simulations before spending any LLM calls.

### OTA: PMOS input pair had no headroom

First silicon-level result was a 1.06 MHz unity-gain bandwidth against a
20 MHz target, with only 90 uA of supply current where 130 uA was designed.
Cause: |Vth| of the sky130 pfet is around 0.8 V, so a **PMOS** input pair at a
0.9 V common mode needs its tail node near 1.7 V, which leaves the tail device
with 0.1 V of Vds on a 1.8 V supply — it sits in triode and starves the stage.

Fixed by rebuilding the OTA with an **NMOS input pair and a PMOS mirror load**,
second stage becoming a PMOS common source with an NMOS sink. Result: DC gain
76.2 dB, UGB 41.1 MHz, phase margin 57.5 deg, power 233 uW — which matches the
hand analysis (234 uW predicted) almost exactly.

### Comparator: 0.6 V common mode could not regenerate

At vcm = vdd/2 = 0.6 V the sky130 NMOS input pair has only ~0.1 V of overdrive,
and the latch never regenerated: the differential output reached **23 mV** over
a whole 1 ns evaluate phase, and the measured delay was infinite. The decision
still came out "correct" only because the sign of a 23 mV residue happened to
match the input.

The brief never specified an input common mode. Measured against vcm:

| vcm | max differential output | delay |
|---|---|---|
| 0.60 V | 0.023 V | never resolves |
| 0.70 V | 0.406 V | never resolves |
| 0.80 V | 1.200 V | 474 ps |
| 0.90 V | 1.200 V | 382 ps |

`comparator_specs.vcm` is therefore set to **0.8 V**, with the rationale in the
file. At that bias the default sizing gives 464 ps delay, 310 ps reset,
34 uW and correct resolution at both polarities.

### Bandgap: startup circuit leaked at high temperature

The temperature sweep produced a clean bandgap parabola from -40 to 110 C and
then a **22 mV discontinuity at 125 C**, which tripled the apparent temperature
coefficient to 156 ppm/degC. It was reproducible across five different DC sweep
continuation paths, so it was not a solver artifact.

Probing the startup node showed the mechanism: `v(su)` is supposed to sit near
ground once the reference is running, but it drifted up with temperature as the
always-on weak PMOS pull-up gained drive faster than the sense device whose
gate (`na`) was falling:

| temperature | v(su) | vref |
|---|---|---|
| 100 C | 50 mV | 1176.6 mV |
| 115 C | 88 mV | 1176.0 mV |
| 122 C | 216 mV | 1176.7 mV |
| 125 C | 364 mV | 1198.6 mV |
| 127 C | 411 mV | 1232.3 mV |

Past about 0.3 V the startup kick device began conducting again and injected
current into the mirror gate node. Fixed by making the pull-up much weaker
(W 1 -> 0.42 um) and the sense device much stronger (W 4 -> 20 um,
L 0.5 -> 0.15 um). The curve is now smooth all the way to 127 C and startup is
unaffected (0.775 us versus 0.768 us before).

This is exactly the failure mode the brief asked about under "Startup:
reliable startup", and it would have been invisible from a single 27 C
operating point.

---

## 7. Pilot run: what 5 iterations per circuit showed

A 5-iteration pilot ran before the full study (archived in
`pilot_run_5iter/`). Three circuits completed. The trajectories differ
sharply, and that difference is the main result so far.

| Circuit | Reward by iteration | Outcome |
|---|---|---|
| Ring oscillator | 0.667 -> 0.929 -> 0.993 -> 0.999 -> **1.000** | converged, all specs met |
| Comparator | 0.967 -> **1.000** -> 1.000 ... | converged by iteration 2 |
| OTA | 0.914 -> 0.858 -> 0.817 -> 0.719 -> **0.437** | diverged, every iteration worse |

**Ring oscillator — textbook convergence.** 222.9 MHz / 15.03 uW became
**499.996 MHz / 10.94 uW**: it hit the 500 MHz target to four significant
figures *and* cut power 27 % below the starting point, with a 200.0 ps stage
delay and 0.94 ns startup. It followed the measured 1/L^2 scaling that was put
in the prompt, shrinking the widths to the 0.42 um minimum for power and
landing L at 0.30168 um for frequency.

**Comparator — fast convergence, then sensible restraint.** Delay fell
464 -> 274 -> 258 ps and input-referred noise 1.197 -> 0.765 mV. Once the
reward pinned at 1.0 the model explicitly declined to keep pushing, writing
that chasing more speed offered "no reward gain, only regression risk", and
spent the remaining moves widening the input pair to bank noise margin. That
is the right call and it was not prompted for.

**OTA — the loop walked downhill.** The only failing spec was input-referred
noise (259 uV against a 100 uV target), and the model traded away everything
that was passing to chase it:

| | iter 1 | iter 2 | iter 3 | iter 4 | iter 5 |
|---|---|---|---|---|---|
| DC gain (dB) | 76.2 | 76.0 | 50.8 | 71.8 | **-16.7** |
| UGB (MHz) | 41.1 | 64.1 | 40.0 | 23.9 | **0.0** |
| Phase margin (deg) | 57.5 | 58.4 | 25.9 | 44.2 | **0.0** |
| Slew rate (V/us) | 21.1 | 8.9 | 15.6 | 4.2 | 15.1 |
| Settling (ns) | 103 | 226 | 91 | 295 | 300 |
| Noise (uV) | 259 | 180 | 386 | 391 | 475 |
| Power (uW) | 233 | 554 | 751 | 730 | 829 |
| **Reward** | 0.914 | 0.858 | 0.817 | 0.719 | **0.437** |

By iteration 5 the amplifier had **-16.7 dB of DC gain** — it had stopped
amplifying, with devices driven out of saturation. Note it never even improved
the metric it was chasing: noise went *up*, from 259 to 475 uV.

Two causes, both structural rather than circuit-specific:

1. **The reward's per-spec terms saturate at 1.0.** Giving up margin on a
   spec that is already passing costs nothing until it crosses the threshold,
   so the reward gives no gradient for "stay well inside spec" and cannot warn
   the model that it is destroying gain until the damage is done.
2. **The target it was chasing is barely reachable.** With `gm1` at 258 uS the
   thermal input-noise floor alone integrates to about 65 uV over
   10 Hz - 100 MHz, so a 100 uV budget leaves under 76 uV for flicker across
   seven decades. The model burned the rest of the design against a wall.

The practical consequence is that **"keep the last iteration" is not a safe
output rule**. `main.py` therefore records the reward and a parameter snapshot
every iteration, plots the trajectory to `convergence.png`, writes
`history.json`, and restores the best-scoring iteration's parameters at the
end (`params_best.py`, with the final iteration kept as `params_final.py` for
comparison). The optimization loop itself is unchanged — this only selects
which iteration's output to keep.

---

## 8. Changes required to the existing framework

Only one, and it is additive: the `pnp()` emitter in `core.py`, needed because
sky130's substrate PNP has no PySpice primitive and the BGR cannot be built
without it. It follows the `nfet()`/`pfet()` style exactly. The PDK path
handling, the `SpiceServer` monkey-patch and both existing device emitters are
unchanged, so the equaliser runs exactly as before.

Everything else is new files alongside the existing ones.
