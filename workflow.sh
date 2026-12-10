#!/usr/bin/env bash
set -euo pipefail

usage() {
    cat <<'EOF'
Usage: ./workflow.sh -i INPUT -o OUTPUT_DIRECTORY [-c CONDITIONS_DIRECTORY] [-s SCALE]

INPUT is a ChargeAI dataset directory, one scan directory, or a
*_peaks.csv in <scan>/charge/<run>/results/.
SCALE is linear, log, or both (default: both).
Set PYTHON to use a specific Python interpreter with Matplotlib installed.
EOF
}

input=
output=
conditions=()
scale=both
while getopts ':i:o:c:s:h' option; do
    case "$option" in
        i) input=$OPTARG ;;
        o) output=$OPTARG ;;
        c) conditions=(--conditions "$OPTARG") ;;
        s) scale=$OPTARG ;;
        h) usage; exit 0 ;;
        :) printf 'Option -%s requires a value.\n' "$OPTARG" >&2; exit 2 ;;
        \?) usage >&2; exit 2 ;;
    esac
done
shift "$((OPTIND - 1))"

if [[ -z "$input" || -z "$output" || $# -ne 0 ]]; then
    usage >&2
    exit 2
fi
if [[ "$scale" != linear && "$scale" != log && "$scale" != both ]]; then
    printf 'Invalid scale: %s\n' "$scale" >&2
    exit 2
fi

repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
python=${PYTHON:-python3}
export PYTHONDONTWRITEBYTECODE=1
if ! "$python" -c 'import matplotlib' >/dev/null 2>&1; then
    printf 'Set PYTHON to a Python interpreter with Matplotlib installed (%s could not import it).\n' "$python" >&2
    exit 1
fi

csv="$output/charge_fit_results.csv"
"$python" "$repo/scripts/extract_charge_fits.py" --data "$input" --output "$csv" ${conditions[@]+"${conditions[@]}"}
"$python" "$repo/scripts/plot_charge_fits.py" --input "$csv" --output "$output/plots" --scale "$scale"
"$python" "$repo/scripts/charge_diagnostics.py" --data "$input" --output "$output" --scale "$scale"
