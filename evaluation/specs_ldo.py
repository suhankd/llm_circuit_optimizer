from dataclasses import dataclass

@dataclass

class ldo_specs:

    vin_nominal = 1.8
    vout_target = 1.2
    vref = 0.6

    iload_min = 0.0
    iload_max = 50e-3

    dropout_max = 200e-3

    load_regulation_max = 10e-3
    line_regulation_max = 10e-3

    line_vin_low = 1.7
    line_vin_high = 1.9

    phase_margin_min = 60.0
    stability_loads = (0.0, 1e-3, 10e-3, 50e-3)

    iq_max = 100e-6

    transient_deviation_max = 50e-3
    settling_time_max = 10e-6
    settling_band = 10e-3

    power_max = 100e-3

    temp_min = -40
    temp_max = 125


ldo_bounds = {
    "W_pass":  (10.0, 100.0),
    "L_pass":  (0.15, 0.5),
    "nf_pass": (1, 40),
    "M_pass":  (1, 120),
    "W_in":    (1.0, 100.0),
    "L_in":    (0.15, 4.0),
    "W_mir":   (1.0, 100.0),
    "L_mir":   (0.15, 4.0),
    "W_tail":  (1.0, 100.0),
    "L_tail":  (0.15, 4.0),
    "W_bias":  (1.0, 100.0),
    "L_bias":  (0.15, 4.0),
    "Ibias":   (1e-6, 50e-6),
    "Rfb_top": (10e3, 5e6),
    "Rfb_bot": (10e3, 5e6),
    "Rc":      (0.0, 500e3),
    "Cc":      (0.0, 50e-12),
    "Cout":    (10e-12, 1e-6),
}
