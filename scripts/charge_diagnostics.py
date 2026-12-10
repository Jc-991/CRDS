"""Extract scan-end QA plots and assemble a local PDF slide deck."""

import argparse
from collections import defaultdict
import csv
from pathlib import Path
import shutil
import subprocess

from extract_charge_fits import SERIES
from plot_charge_fits import number


def read_rows(path, delimiter=","):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle, delimiter=delimiter))


def run_index(run):
    return int(run.rsplit("-", 1)[1])


def boundary_runs(kept, skipped, scale):
    inventory = defaultdict(set)
    visible = defaultdict(set)
    for row in kept:
        scan, run = row["scan"], row["run"]
        inventory[scan].add(run)
        mean = number(row["mean"])
        if (row["scheme"] == "Fit" and row["fit_status"] == "fitted"
                and row["condition_status"] == "matched" and number(row["v_over_p"]) is not None
                and mean is not None and (mean > 0 if scale == "log" else mean >= 0)):
            visible[scan, row["series"]].add(run)
    for row in skipped:
        inventory[row["scan"]].add(row["run"])
    for (scan, series), runs in sorted(visible.items()):
        ordered = sorted(inventory[scan], key=run_index)
        indices = [index for index, run in enumerate(ordered) if run in runs]
        first, last = indices[0], indices[-1]
        if first:
            yield scan, series, ordered[first], ordered[first - 1], "before"
        if last + 1 < len(ordered):
            yield scan, series, ordered[last], ordered[last + 1], "after"


def estimator_page(source, target):
    if not source.is_file():
        return None
    pages = subprocess.check_output(["pdftotext", "-layout", str(source), "-"], text=True)
    for index, page in enumerate(pages.split("\f"), start=1):
        if "Waveform estimator distributions" in " ".join(page.split()):
            subprocess.run(
                ["pdftoppm", "-f", str(index), "-l", str(index), "-png", "-r", "150",
                 "-singlefile", str(source), str(target.with_suffix(""))],
                check=True,
            )
            return index
    return None


def draw_slide(deck, title, subtitle, image=None, note=""):
    from reportlab.lib.utils import ImageReader

    deck.setFillColorRGB(0.08, 0.16, 0.24)
    deck.setFont("Helvetica-Bold", 25)
    deck.drawString(34, 499, title)
    deck.setFont("Helvetica", 13)
    deck.drawString(34, 475, subtitle)
    if image:
        picture = ImageReader(str(image))
        width, height = picture.getSize()
        factor = min(892 / width, 405 / height)
        deck.drawImage(picture, (960 - width * factor) / 2, 49,
                       width * factor, height * factor)
    deck.setFont("Helvetica", 11)
    deck.drawString(34, 26, note)
    deck.drawRightString(926, 26, str(deck.getPageNumber()))
    deck.showPage()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True,
                        help="workflow results directory")
    parser.add_argument("--scale", choices=("linear", "log", "both"), default="both")
    parser.add_argument("--diagnostics-only", action="store_true",
                        help="extract QA figures without generating slides")
    args = parser.parse_args()
    for command in ("pdftotext", "pdftoppm"):
        if not shutil.which(command):
            parser.error(f"{command} is required to extract source diagnostic pages (Poppler)")

    from reportlab.pdfgen import canvas

    dataset = args.data.resolve()
    if dataset.is_file():
        dataset = dataset.parents[4]
    elif (dataset / "charge").is_dir():
        dataset = dataset.parent
    output = args.output
    diagnostics = output / "diagnostics"
    diagnostics.mkdir(parents=True, exist_ok=True)
    kept = read_rows(output / "charge_fit_results.csv")
    skipped = read_rows(output / "bad_runs.log", delimiter="\t")
    retained_count = len({(row["scan"], row["run"]) for row in kept})
    deck = None
    if not args.diagnostics_only:
        deck = canvas.Canvas(str(output / "charge_diagnostics_slides.pdf"), pagesize=(960, 540))
        deck.setTitle("ChargeAI scan results and run diagnostics")
        draw_slide(
            deck, "ChargeAI scan results",
            f"{retained_count} retained runs · {len(skipped)} skipped runs",
            note="A run is retained when both step-height peaks have usable Gaussian fits.",
        )
    for series in (SERIES.values() if deck else ()):
        for scale in (("linear",) if args.scale == "linear" else ("log", "linear")
                      if args.scale == "both" else ("log",)):
            plots = sorted((output / "plots" / "streaming").glob(
                f"*_{series}_combined_streaming_{scale}.png"
            ))
            if plots and kept:
                draw_slide(deck, series, f"Combined streaming plot · {scale} scale", plots[0],
                           "Points show Gaussian fit means. Bars show ± one fitted Gaussian width.")
                break
        physics_scale = "log" if args.scale == "log" else "linear"
        overlays = sorted((output / "plots" / "overlays").glob(
            f"*_{series}_overlay_{physics_scale}_run_ids.png"
        ))
        if overlays and kept:
            draw_slide(deck, series, f"Physics overlay · {physics_scale} scale", overlays[0],
                       "Run IDs identify successful fits on the reduced-voltage axis.")

    manifest = []
    status_by_run = {(row["scan"], row["run"]): row for row in skipped}
    sources_by_run = {}
    scales = ("linear", "log") if args.scale == "both" else (args.scale,)
    boundaries = (
        (scale, *boundary)
        for scale in scales
        for boundary in boundary_runs(kept, skipped, scale)
    )
    for physics_scale, scan, series, boundary, run, side in boundaries:
        if (scan, run) in sources_by_run:
            manifest.append((scan, series, physics_scale, side, boundary, run,
                             *sources_by_run[scan, run]))
            continue
        folder = dataset / scan / "charge" / run / "results"
        sources = sorted(folder.glob("*_diagnostics.pdf"))
        sources = [path for path in sources if not path.name.endswith("_self_diagnostics.pdf")]
        target = diagnostics / f"{run}_estimator_distributions.png"
        source = sources[0] if len(sources) == 1 else None
        page = estimator_page(source, target) if source else None
        row = status_by_run.get((scan, run))
        status = (f"Step-height fits  ·  Peak 1 {row['step_height_peak_1']}  ·  Peak 2 {row['step_height_peak_2']}"
                  if row else "This run passed the scan-level step-height filter.")
        note = ("Readout saturation reported. Step-height and template distributions pile up near 8,000 mV."
                if run == "prp1-05" and page else status)
        if deck:
            draw_slide(deck, f"{run} · {scan}", "Neighbor of a plotted run" if page else "QA page unavailable",
                       target if page else None, note)
        sources_by_run[scan, run] = (
            row["reason"] if row else "retained",
            str(source.relative_to(dataset)) if source else "", page or "",
            target.name if page else "",
        )
        manifest.append((scan, series, physics_scale, side, boundary, run,
                         *sources_by_run[scan, run]))
    if deck:
        deck.save()
    with (diagnostics / "boundary_runs.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(("scan", "series", "scale", "side", "plotted_boundary", "run", "run_status",
                         "source_pdf", "source_page", "image"))
        writer.writerows(manifest)
    print(f"Wrote {len(manifest)} boundary references for {len(sources_by_run)} runs to {diagnostics}")
    if deck:
        print(f"Slides: {output / 'charge_diagnostics_slides.pdf'}")


if __name__ == "__main__":
    main()
