from dataclasses import dataclass

@dataclass

class bgr_specs:

    vin_nominal = 1.8
    vref_target = 1.2

    temp_min = -40
    temp_max = 125
    temp_step = 25

    tc_max = 50.0            # ppm/degC

    line_regulation_max = 1e-3   # V per V
    line_vin_low = 1.7
    line_vin_high = 1.9
    line_vin_start = 1.4
    line_vin_stop = 2.0

    psrr_min_db = 40.0
    psrr_frequency = 100.0

    noise_max = 100e-6
    noise_fmin = 0.1
    noise_fmax = 100e3

    iq_max = 100e-6

    startup_time_max = 200e-6
    startup_vref_min = 1.0

    power_max = 200e-6


bgr_bounds = {
    "W_mir":  (1.0, 100.0),
    "L_mir":  (0.5, 10.0),
    "W_in":   (1.0, 100.0),
    "L_in":   (0.3, 8.0),
    "W_load": (1.0, 100.0),
    "L_load": (0.3, 8.0),
    "W_tail": (1.0, 100.0),
    "L_tail": (0.3, 8.0),
    "Ibias":  (0.5e-6, 30e-6),
    "R1":     (1e3, 50e3),
    "R2":     (10e3, 500e3),
    "R3":     (10e3, 500e3),
    "N_pnp":  (2, 32),
    "Cc":     (0.0, 50e-12),
    "Cref":   (0.0, 100e-12),
}
