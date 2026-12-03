from dataclasses import dataclass

@dataclass

class ota_specs:

    vdd_nominal = 1.8
    vcm = 0.9

    cload = 2e-12            # fixed testbench load, not an optimisation variable

    dc_gain_min_db = 60.0
    ugb_min = 20e6
    phase_margin_min = 60.0

    slew_rate_min = 10e6     # V/s  (10 V/us)
    settling_time_max = 100e-9
    settling_band = 1e-3

    step_low = 0.6
    step_high = 1.2

    noise_max = 100e-6
    noise_fmin = 10.0
    noise_fmax = 100e6

    output_swing_min = 0.8
    swing_tolerance = 20e-3

    power_max = 1e-3

    temp_min = -40
    temp_max = 125


ota_bounds = {
    "W_in":   (1.0, 100.0),
    "L_in":   (0.15, 8.0),
    "W_mir":  (1.0, 100.0),
    "L_mir":  (0.15, 8.0),
    "W_tail": (1.0, 100.0),
    "L_tail": (0.15, 8.0),
    "W_bias": (1.0, 100.0),
    "L_bias": (0.15, 8.0),
    "W_2nd":  (1.0, 100.0),
    "L_2nd":  (0.15, 8.0),
    "W_cs":   (1.0, 100.0),
    "L_cs":   (0.15, 8.0),
    "Ibias":  (1e-6, 100e-6),
    "Cc":     (0.1e-12, 20e-12),
    "Rz":     (0.0, 100e3),
}
