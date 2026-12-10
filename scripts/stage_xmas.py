"""Stage the flat xmas_charge_peaks CSVs in the ChargeAI layout for workflow.sh.

Creates <output>/data/<scan>/charge/<run>/results/<run>_peaks.csv (symlinks)
and <output>/conditions/<scan>.md run-condition tables parsed from filenames:
  waveforms_[methaneFracX_]FC_5kV_THGEM[sS]_V1_V2_V3_V4_Pmbar.csv
V2 is -100 V in every December 2025 run; the Pressure filenames drop its sign,
so V2 is always taken as -abs(V2). Runs are numbered in order of the scanned
variable (V4, pressure, or methane fraction).
"""

import argparse
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SCANS = {"Voltage": ("xmas-voltage", "xv"), "Pressure": ("xmas-pressure", "xp"),
         "MethaneFrac": ("xmas-methane", "xm")}
NAME = re.compile(r"waveforms_(?:methaneFrac(?P<ch4>[\d.]+)_)?FC_5kV_THGEMs_"
                  r"(?P<v1>-?\d+)_(?P<v2>-?\d+)_(?P<v3>-?\d+)_(?P<v4>-?\d+)_(?P<p>\d+)mbar\.csv",
                  re.IGNORECASE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data/20261209/xmas_charge_peaks")
    parser.add_argument("--output", type=Path, default=ROOT / "results/xmas_CRDS_1209/xmas-charge-peaks-input")
    args = parser.parse_args()
    header = ("| Run | Settings ID | V0 (V) | V1 (V) | V2 (V) | V3 (V) | V4 (V) | Pressure (mbar) "
              "| Methane (%) | Exposure (s) | V43+21/P (kV/bar) |\n|---|---|" + "---:|" * 9)
    (args.output / "conditions").mkdir(parents=True, exist_ok=True)
    for folder, (scan, prefix) in SCANS.items():
        runs = []
        for path in sorted((args.data / folder).glob("*.csv")):
            match = NAME.fullmatch(path.name)
            if not match:
                raise ValueError(f"Unrecognised filename: {path}")
            v1, v2, v3, v4 = (float(match[k]) for k in ("v1", "v2", "v3", "v4"))
            v2 = -abs(v2)
            pressure, ch4 = float(match["p"]), match["ch4"]
            key = {"Voltage": v4, "Pressure": pressure}.get(folder, float(ch4 or 0))
            runs.append((key, path, v1, v2, v3, v4, pressure, ch4))
        lines = [header]
        for index, (_, path, v1, v2, v3, v4, pressure, ch4) in enumerate(sorted(runs), start=1):
            run = f"{prefix}-{index:02d}"
            target = args.output / "data" / scan / "charge" / run / "results" / f"{run}_peaks.csv"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.unlink(missing_ok=True)
            target.symlink_to(path.resolve())
            vp = (v4 - v3 + v2 - v1) / pressure
            lines.append(f"| {run} | {run} | -5000.0 | {v1} | {v2} | {v3} | {v4} | {pressure} "
                         f"| {ch4 or 'N/A'} | not verified | {vp:.4f} |  <!-- {path.name} -->")
        (args.output / "conditions" / f"{scan}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"{scan}: {len(runs)} runs")


if __name__ == "__main__":
    main()
