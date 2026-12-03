from dataclasses import dataclass

@dataclass

class comparator_specs:

    vdd_nominal = 1.2

    # The brief set no input common mode. 0.8 V is the lowest measured value
    # at which the latch regenerates reliably; vdd/2 leaves it undecided.
    vcm = 0.8

    vin_diff = 10e-3

    clock_frequency = 500e6

    delay_max = 500e-12
    delay_threshold = 0.6    # half of vdd on the differential output

    offset_max = 10e-3
    offset_search = 50e-3

    noise_max = 1e-3
    noise_fmin = 10e6
    noise_fmax = 10e9

    power_max = 100e-6
    energy_max = 200e-15

    reset_time_max = 500e-12
    reset_level = 0.95

    temp_min = -40
    temp_max = 125


comparator_bounds = {
    "W_clk":  (1.0, 100.0),
    "L_clk":  (0.15, 1.0),
    "W_in":   (0.5, 100.0),
    "L_in":   (0.15, 1.0),
    "W_nl":   (0.5, 50.0),
    "L_nl":   (0.15, 1.0),
    "W_pl":   (0.5, 50.0),
    "L_pl":   (0.15, 1.0),
    "W_pre":  (0.5, 50.0),
    "L_pre":  (0.15, 1.0),
    "W_prex": (0.5, 50.0),
    "Cload":  (0.0, 100e-15),
}
