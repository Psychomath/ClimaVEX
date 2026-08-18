"""Refits scenarios.SOIL_RESPONSE -- z_soil ~ b_rain*z_rain + b_temp*z_temp --
on the current panel, and prints the values to paste back into scenarios.py.

WHY THIS NEEDS RE-RUNNING WHEN THE PANEL CHANGES. SOIL_RESPONSE is how
build_projections.py's CMIP6 deltas move soil moisture, since CMIP6 supplies
no soil variable of its own. It was fit once, by hand, and hardcoded into
scenarios.py rather than derived reproducibly -- exactly the kind of thing
this project's own history (build_history.py's docstring) flags as a problem
for a dataset you can't regenerate. Any change to the panel the coefficients
were fit on -- new regions, a different soil normalization, a longer history
window -- should be followed by re-running this and updating the constant,
not left silently stale.

This is an OLS fit, not the affected quantity itself: z_soil is a per-region-
month z-score, invariant to a per-region AFFINE rescale of soil_moisture_pct
(what switching from a flat wilting-point/field-capacity constant to
per-region SoilGrids-derived ones actually is) except through clipping at
[0, 100] -- so these coefficients are expected to move only slightly, not
qualitatively, when soil normalization changes. Refitting rather than
assuming that is what makes it a measurement instead of a guess.

Run: ml-service/.venv/Scripts/python.exe -m experiments.fit_soil_response
"""

from __future__ import annotations

import sys
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np

from dataset import build_panel


def main() -> None:
    panel = build_panel()
    x = panel[["z_rain", "z_temp"]].to_numpy()
    y = panel["z_soil"].to_numpy()

    # No intercept: z_soil, z_rain and z_temp are each already centered at ~0
    # by construction (they're anomalies against their own region-month
    # climatology), so an intercept would just fit noise around zero.
    coefficients, residuals, rank, singular_values = np.linalg.lstsq(x, y, rcond=None)
    b_rain, b_temp = coefficients

    predicted = x @ coefficients
    ss_res = float(np.sum((y - predicted) ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r_squared = 1 - ss_res / ss_tot

    print(f"Fit on {len(panel)} region-months.")
    print(f"  z_soil ~ {b_rain:+.3f}*z_rain {b_temp:+.3f}*z_temp   (R^2 = {r_squared:.3f})")
    print()
    print("Paste into scenarios.py:")
    print(
        f'SOIL_RESPONSE = {{"z_rain": {b_rain:.3f}, "z_temp": {b_temp:.3f}, '
        f'"r_squared": {r_squared:.3f}}}'
    )

    if b_rain <= 0 or b_temp >= 0:
        print(
            "\nWARNING: sign check failed -- expected z_rain > 0 (rain wets the soil) "
            "and z_temp < 0 (heat dries it). Investigate before trusting this fit."
        )


if __name__ == "__main__":
    main()
