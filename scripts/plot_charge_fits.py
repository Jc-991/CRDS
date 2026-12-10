"""Plot fitted peak centres by run, reduced voltage, and scan."""

import argparse
from collections import defaultdict
import csv
import math
from pathlib import Path

from extract_charge_fits import ROOT, SERIES

ESTIMATOR_LABELS = {
    "Ev50": ("V50", "mV"),
    "Ep1": ("p1 slope", "mV/µs"),
    "Esh": ("Step height", "mV"),
}
VP_LABEL = r"$V_{43+21}/P$ (kV bar$^{-1}$)"


def number(value):
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def draw(ax, rows, streaming, scale, color, label, annotations, start):
    marker = "s" if label.startswith("pressure-") else "o"
    points = []
    for index, row in enumerate(rows):
        if row["scheme"] != "Fit" or row["fit_status"] != "fitted":
            continue
        if not streaming and row["condition_status"] != "matched":
            continue
        x = start + index if streaming else number(row["v_over_p"])
        y = number(row["mean"])
        if x is None or y is None or (scale == "log" and y <= 0):
            continue
        width = number(row["width"])
        if width is not None and width >= 0:
            ax.errorbar(x, y, yerr=width, fmt="none", ecolor=color,
                        alpha=0.7, capsize=2, zorder=2)
        points.append((x, y))
        if annotations is not None and (scale == "log" or y >= 0):
            annotations.append((row["run"], x, y, color))
    if points:
        x, y = zip(*points)
        ax.scatter(x, y, marker=marker, edgecolors=color,
                   facecolors="none" if marker == "s" else color,
                   label=label, zorder=3)
    return len(points)


def annotate_runs(fig, ax, annotations):
    from matplotlib.text import Text

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    bounds = ax.get_window_extent(renderer)
    occupied = []
    offsets = [(dx, dy) for distance in range(6, 110, 9)
               for dx, dy in ((5, distance), (-5, distance), (5, -distance), (-5, -distance))]
    for run, x, y, color in annotations:
        label = ax.annotate(
            run, (x, y), xytext=offsets[0], textcoords="offset points", fontsize=6,
            color=color, arrowprops={"arrowstyle": "-", "color": color, "lw": 0.45},
        )
        for dx, dy in offsets:
            label.set_position((dx, dy))
            label.set_ha("left" if dx > 0 else "right")
            label.set_va("bottom" if dy > 0 else "top")
            label.update_positions(renderer)
            box = Text.get_window_extent(label, renderer).expanded(1.06, 1.15)
            if (bounds.contains(box.x0, box.y0) and bounds.contains(box.x1, box.y1)
                    and not any(box.overlaps(previous) for previous in occupied)):
                break
        occupied.append(box)


def render(plt, groups, series, mode, scale, output, annotate=False):
    combined = mode == "combined_streaming"
    streaming = combined or mode == "streaming"
    rows = next(iter(groups.values()))
    width = max(8, len(rows) * 0.45) if streaming else (12 if annotate else 8)
    if combined:
        width = max(11, min(22, sum(map(len, groups.values())) * 0.27))
    fig, ax = plt.subplots(figsize=(width, 7 if annotate or combined else 5))
    colors = plt.get_cmap("tab10").colors
    annotations = [] if annotate else None
    count = start = 0
    centres = []
    for i, (scan, records) in enumerate(groups.items()):
        count += draw(ax, records, streaming, scale, colors[i % len(colors)],
                      scan, annotations, start)
        if combined:
            if start:
                ax.axvline(start - 0.5, color="0.8", linewidth=0.8, zorder=1)
            centres.append(start + (len(records) - 1) / 2)
            start += len(records)
    if scale == "log" and not count:
        plt.close(fig)
        return False
    ax.set_yscale(scale)
    if scale == "linear":
        ax.set_ylim(bottom=0)
    if combined:
        labels = [scan.removeprefix("voltage-run-").removeprefix("pressure-")
                  for scan in groups]
        ax.set_xticks(centres, labels)
        ax.set_xlim(-0.5, start - 0.5)
        ax.set_xlabel("Run order within each scan (date or pressure pass)")
    elif streaming:
        ax.set_xticks(range(len(rows)), [row["run"] for row in rows],
                      rotation=60, ha="right")
        ax.set_xlabel("Run (acquisition order)")
    else:
        ax.set_xlabel(VP_LABEL)
    estimator, unit = ESTIMATOR_LABELS[series[:-2]]
    ax.set_ylabel(rf"$S_{{C,\mathrm{{{series}}}}}^{{\mathrm{{norm}}}}$ ({unit})")
    title = f"{estimator}, peak {series[-1]} · Fit mean ± σ"
    ax.set_title(f"{next(iter(groups))} · {title}" if len(groups) == 1 else title)
    ax.grid(axis="y" if combined else "both", alpha=0.25)
    if mode == "overlay" and count:
        if annotate:
            ax.margins(x=0.12, y=0.15)
            ax.legend(fontsize=8, ncol=2, loc="upper left", bbox_to_anchor=(1.01, 1),
                      borderaxespad=0)
        else:
            ax.legend(fontsize=8, ncol=2)
    if not count:
        ax.text(0.5, 0.5, "No eligible fits", transform=ax.transAxes,
                ha="center", va="center")
    fig.tight_layout()
    if annotations:
        annotate_runs(fig, ax, annotations)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=150)
    plt.close(fig)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "charge_fit_results.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "charge_fit_plots")
    parser.add_argument("--scale", choices=("linear", "log", "both"), default="both")
    args = parser.parse_args()

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    grouped = defaultdict(lambda: defaultdict(list))
    with args.input.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            grouped[row["series"]][row["scan"]].append(row)
    if not grouped:
        print(f"No eligible runs in {args.input}. Skipped plotting.")
        return

    scales = ("linear", "log") if args.scale == "both" else (args.scale,)
    count = 0
    for series in SERIES.values():
        groups = dict(sorted(grouped[series].items(),
                             key=lambda item: (not item[0].startswith("voltage-"), item[0])))
        if not groups:
            continue
        for rows in groups.values():
            rows.sort(key=lambda row: int(row["run"].rsplit("-", 1)[1]))
        for scale in scales:
            for scan, rows in groups.items():
                for mode in ("streaming", "physics"):
                    path = args.output / scan / f"{count:03d}_{series}_{mode}_{scale}.png"
                    count += render(plt, {scan: rows}, series, mode, scale, path)
            path = args.output / "overlays" / f"{count:03d}_{series}_overlay_{scale}.png"
            count += render(plt, groups, series, "overlay", scale, path)
            path = args.output / "overlays" / f"{count:03d}_{series}_overlay_{scale}_run_ids.png"
            count += render(plt, groups, series, "overlay", scale, path, annotate=True)
            path = args.output / "streaming" / f"{count:03d}_{series}_combined_streaming_{scale}.png"
            count += render(plt, groups, series, "combined_streaming", scale, path)
    print(f"Wrote {count} plots to {args.output}")


if __name__ == "__main__":
    main()
