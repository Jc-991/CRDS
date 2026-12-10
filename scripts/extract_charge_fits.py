"""Join the six ChargeAI peak-fit series to the ORDS run conditions."""

import argparse
import csv
from itertools import product
from math import isfinite
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
CONDITIONS = ROOT.parent / "ORDS/results/reports/raw_data_summary_2026-11-23/01_run_conditions"
ESTIMATORS = {"v50_mV": "Ev50", "p1_mV_us": "Ep1", "step_height_mV": "Esh"}
SERIES = {
    (estimator, peak): f"{label}P{peak}"
    for peak, (estimator, label) in product(("1", "2"), ESTIMATORS.items())
}
FIT_FIELDS = (
    "scheme", "status", "fit_status", "unit", "n_valid", "n_total",
    "mean", "mean_se", "width", "width_se", "yield", "yield_se",
)
FIELDS = (
    "scan", "run", "series", "estimator", "peak", *FIT_FIELDS, "settings_id",
    "v_over_p", "condition_status", "condition_source", "peak_source",
)


def load_conditions(directory):
    conditions = {}
    for path in sorted(directory.glob("*.md")):
        for line in path.read_text(encoding="utf-8").splitlines():
            columns = [value.strip() for value in line.strip("|").split("|")]
            if not re.fullmatch(r"[a-z][a-z0-9]*-\d+", columns[0]):
                continue
            run, settings_id, _, v1, v2, v3, v4, pressure, *_ = columns
            if run in conditions:
                raise ValueError(f"Duplicate run conditions for {run}")
            try:
                vp = (float(v4) - float(v3) + float(v2) - float(v1)) / float(pressure)
            except (ValueError, ZeroDivisionError):
                vp = ""
            status = "matched" if vp != "" else "missing_v_over_p"
            if run != settings_id:
                status = "settings_id_mismatch"
            conditions[run] = {
                "settings_id": settings_id, "v_over_p": vp,
                "condition_status": status, "condition_source": path.name,
            }
    if not conditions:
        raise ValueError(f"No ORDS run conditions found in {directory}")
    return conditions


def usable_step_height(row):
    if row.get("fit_status") != "fitted":
        return False
    try:
        return isfinite(float(row["mean"]))
    except (ValueError, TypeError):
        return False


def extract(dataset, conditions, bad_runs, scan_filter=None):
    dataset = dataset.resolve()
    peak_file = None
    if dataset.is_file():
        peak_file = dataset
        if not peak_file.name.endswith("_peaks.csv") or (
            peak_file.parent.name != "results" or peak_file.parents[2].name != "charge"
        ):
            raise ValueError("Expected a *_peaks.csv under <scan>/charge/<run>/results/")
        dataset = peak_file.parents[4]
        candidates = [peak_file.parent]
    elif (dataset / "charge").is_dir():
        candidates = dataset.glob("charge/*/results")
        dataset = dataset.parent
    else:
        candidates = dataset.glob("*/charge/*/results")
    folders = sorted(
        candidates,
        key=lambda p: (p.parts[-4], int(p.parent.name.rsplit("-", 1)[1])),
    )
    if scan_filter:
        folders = [folder for folder in folders if folder.parts[-4] == scan_filter]
    if not folders:
        raise ValueError(f"No ChargeAI run folders found in {dataset} for {scan_filter or 'any scan'}")
    for folder in folders:
        scan, _, run, _ = folder.parts[-4:]
        selected = {}
        for path in [peak_file] if peak_file else sorted(folder.glob("*_peaks.csv")):
            with path.open(newline="", encoding="utf-8-sig") as handle:
                for row in csv.DictReader(handle):
                    key = row["estimator"], row["peak"]
                    if row["scheme"] != "Fit" or key not in SERIES:
                        continue
                    if key in selected:
                        raise ValueError(f"Duplicate Fit result for {run}, {key}: {path}")
                    selected[key] = {
                        **{field: row[field] for field in FIT_FIELDS},
                        "peak_source": path.relative_to(dataset).as_posix(),
                    }
        step_rows = [selected.get(("step_height_mV", peak), {}) for peak in ("1", "2")]
        usable_count = sum(usable_step_height(row) for row in step_rows)
        if usable_count < 2:
            statuses = [
                "invalid_mean" if row.get("fit_status") == "fitted" and not usable_step_height(row)
                else row.get("fit_status") or "missing_peak"
                for row in step_rows
            ]
            reason = "one_usable_step_height_fit" if usable_count else "no_usable_step_height_fit"
            bad_runs.append(f"{scan}\t{run}\t{reason}\t{statuses[0]}\t{statuses[1]}")
            continue
        for (estimator, peak), series in SERIES.items():
            yield {
                "scan": scan, "run": run, "series": series,
                "estimator": estimator, "peak": peak,
                **selected.get((estimator, peak), {"fit_status": "missing_peak"}),
                **conditions.get(run, {"condition_status": "missing_run"}),
            }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data/20261209/chargeAI",
                        help="dataset directory, scan directory, or per-run peak CSV")
    parser.add_argument("--scan", help="extract a single scan by directory name")
    parser.add_argument("--conditions", type=Path, default=CONDITIONS,
                        help="directory of ORDS Markdown run-condition tables")
    parser.add_argument("--output", type=Path, default=ROOT / "charge_fit_results.csv")
    args = parser.parse_args()
    bad_runs = []
    rows = list(extract(args.data, load_conditions(args.conditions), bad_runs, args.scan))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} run/series records to {args.output}")
    log = args.output.with_name("bad_runs.log")
    log.write_text(
        "\n".join(["scan\trun\treason\tstep_height_peak_1\tstep_height_peak_2", *bad_runs]) + "\n",
        encoding="utf-8",
    )
    print(f"Skipped {len(bad_runs)} bad runs. Log: {log}")


if __name__ == "__main__":
    main()
