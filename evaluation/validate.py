import math
import re

# Parameter-bound and netlist sanity checks.
#
# The LLM rewrites the params file wholesale, so every iteration the new
# values are checked against the bounds declared in the matching specs
# file before any SPICE run is attempted. Netlists are checked for the
# failure modes that sky130 + ngspice turn into silent wrong answers
# rather than hard errors.

INT_PARAMS = ("nf_pass", "M_pass", "N_pnp", "n_stages")

_BAD_TOKEN = re.compile(r"(?<![A-Za-z0-9_])(None|nan|NaN|inf)(?![A-Za-z0-9_])")


def validate_params(params, bounds):

    errors = []

    for name, (lo, hi) in bounds.items():

        if not hasattr(params, name):
            errors.append(f"{name}: missing from params")
            continue

        value = getattr(params, name)

        if isinstance(value, bool) or not isinstance(value, (int, float)):
            errors.append(f"{name}: not numeric ({value!r})")
            continue

        if not math.isfinite(value):
            errors.append(f"{name}: not finite ({value!r})")
            continue

        if value < lo or value > hi:
            errors.append(
                f"{name}: {value:g} outside [{lo:g}, {hi:g}]"
            )

        if name in INT_PARAMS and int(value) != value:
            errors.append(f"{name}: must be an integer ({value!r})")

    if errors:
        raise ValueError(
            "parameter validation failed:\n  " + "\n  ".join(errors)
        )

    return True


def validate_netlist(netlist):

    errors = []

    if ".lib" not in netlist:
        errors.append("no .lib line — sky130 models would be missing")

    bad = sorted(set(_BAD_TOKEN.findall(netlist)))

    if bad:
        errors.append(
            f"unsubstituted or invalid tokens in netlist: {bad}"
        )

    n_subckt = len(re.findall(r"(?mi)^\.subckt\b", netlist))
    n_ends = len(re.findall(r"(?mi)^\.ends\b", netlist))

    if n_subckt != n_ends:
        errors.append(
            f".subckt/.ends mismatch ({n_subckt} vs {n_ends})"
        )

    # Element names are scoped to their subcircuit, so only the
    # top-level instances are checked for collisions.

    depth = 0
    names = []

    for line in netlist.splitlines():

        line = line.strip()

        if not line:
            continue

        lowered = line.lower()

        if lowered.startswith(".subckt"):
            depth += 1
            continue

        if lowered.startswith(".ends"):
            depth = max(0, depth - 1)
            continue

        if depth or line[0] in "*.+":
            continue

        if line[0].upper() in "XMRCLVIEQ":
            names.append(line.split()[0].lower())

    duplicates = {n for n in names if names.count(n) > 1}

    if duplicates:
        errors.append(
            f"duplicate top-level element names: {sorted(duplicates)}"
        )

    if errors:
        raise ValueError(
            "netlist validation failed:\n  " + "\n  ".join(errors)
        )

    return True
