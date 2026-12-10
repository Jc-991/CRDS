# RDS

New here, or an agent picking this up? Read [docs/START_HERE.md](docs/START_HERE.md) first. It covers the data and results layout, how to run each dataset and what is still to do.

## ChargeAI peak-fit plots

Run the workflow from this directory with Matplotlib and ReportLab in your
Python environment and Poppler (`pdftotext`, `pdftoppm`) on your PATH.

```sh
scripts/workflow.sh -i data/20261209/chargeAI/voltage-run-18-11-26 -o results/Nov_CRDS_1209/voltage-run-18-11-26
scripts/workflow.sh -i data/20261209/chargeAI -o results/Nov_CRDS_1209/all-scans
```

The input can also be a per-run `*_peaks.csv` in the original scan tree.
Set `PYTHON` to select an interpreter, for example
`PYTHON=/opt/anaconda3/bin/python3 scripts/workflow.sh -i data/20261209/chargeAI -o results/Nov_CRDS_1209/all-scans`.

Extraction reads the full-precision `*_peaks.csv` files and keeps the `Fit` rows
for peaks 1 and 2 of V50, p1 slope, and step height. It writes
`charge_fit_results.csv`, including failed fit statuses and placeholders for
missing peaks. The run conditions default to the neighboring ORDS checkout.
Use `-c` if the ORDS Markdown run-condition tables are elsewhere.
Runs are retained only when step-height peaks 1 and 2 both have a usable Fit.
Runs with zero or one usable peak are skipped and listed in `bad_runs.log`.

The plots use the Gaussian fit mean as the charge observable and the fitted
Gaussian width (±σ) for the bars. Values retain their estimator units. Streaming plots use
numeric run order within each scan. Physics plots and cross-scan overlays use
`(V4 - V3 + V2 - V1) / pressure` in kV/bar and require a matching settings ID.
Runs with questionable settings matches remain available in the streaming
plots. Log plots require a positive fitted mean and are skipped when empty.

The workflow writes the CSV and a `plots/` subdirectory to the output directory.
Plot filenames have sequential prefixes starting at `000_` for each invocation.
The `plots/streaming/` folder groups scans in acquisition order on a shared axis.
Use `-s linear` or `-s log` for a single scale.

`charge_diagnostics_slides.pdf` contains the combined streaming plots,
annotated physics overlays, and selected waveform QA pages. For each scan,
charge series, and selected scale, the diagnostics use the acquisition just
before the first visible physics point and just after the last visible point,
where those neighbors exist. Neighbor selection includes both retained and
skipped runs. The extracted pages and their source manifest are in
`diagnostics/`. Use `scripts/charge_diagnostics.py --diagnostics-only` with
`--data` and `--output` to refresh diagnostics without rebuilding the slides.
