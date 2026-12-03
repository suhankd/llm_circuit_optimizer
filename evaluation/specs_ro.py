from dataclasses import dataclass

@dataclass

class ro_specs:

    vdd_nominal = 1.2
    n_stages = 5

    frequency_target = 500e6
    frequency_error_max = 0.05

    power_max = 1e-3

    startup_time_max = 10e-9
    startup_envelope = 0.9

    pvt_variation_max = 0.15
    pvt_corners = ("tt", "ss", "ff", "sf", "fs")
    pvt_vdd = (1.14, 1.20, 1.26)
    pvt_temps = (-40, 25, 125)

    temp_min = -40
    temp_max = 125


ro_bounds = {
    "Wn":    (0.42, 100.0),
    "Wp":    (0.42, 100.0),
    "L":     (0.15, 8.0),
    "Cload": (0.0, 500e-15),
}
