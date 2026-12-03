#!/usr/bin/env bash
# Regenerate every figure the paper references and copy them into the directory
# the manuscript actually reads (planA-20261113/figures/).
#
# Why this exists: the figures are produced by three different scripts in three
# directories, but PAPER_DRAFT.md references them all as figures/<name>.svg
# relative to planA-20261113/. For a while the paper silently read a stale
# planA copy while edits landed in planB, which is how Figure 6 kept an old
# Gen3 floor. One command removes the manual-copy step that caused it.
#
# Naming note: the file stems do not match the printed figure numbers
# (fig2-latency-vs-k.svg is Figure 1, fig1-linkgap-vs-load.svg is Figure 2,
# fig7-capacity.svg is Figure 4, and so on). The stems are kept for stability
# with the generator scripts; this script is the single source of truth for
# what lands where.
#
# Usage: ./make_all_figures.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="$ROOT/planA-20261113/figures"

echo "[1/4] planA: Figure 1, 2, 3"
(cd "$ROOT/planA-20261113" && python3 -I make_figures.py >/dev/null)

echo "[2/4] planB: Figure 5, 6, 7"
(cd "$ROOT/planB-20261124" && python3 -I make_figures.py >/dev/null)

echo "[3/4] planC: Figure 4"
(cd "$ROOT/planC-20261129" && python3 -I make_fig_capacity.py >/dev/null)

echo "[4/4] sync into $DEST"
for f in fig4-app-transfer.svg fig5-bandwidth-floor.svg fig6-repeatability.svg; do
    cp "$ROOT/planB-20261124/figures/$f" "$DEST/$f"
done
cp "$ROOT/planC-20261129/figures/fig7-capacity.svg" "$DEST/fig7-capacity.svg"

# The manuscript must be able to resolve every reference, and every figure must
# carry the shared font stack.
missing=0
for f in fig1-linkgap-vs-load fig2-latency-vs-k fig3-interference \
         fig4-app-transfer fig5-bandwidth-floor fig6-repeatability fig7-capacity; do
    if [[ ! -s "$DEST/$f.svg" ]]; then
        echo "  MISSING $f.svg" >&2; missing=1
    elif ! grep -q 'font-family' "$DEST/$f.svg"; then
        echo "  NO FONT-FAMILY $f.svg" >&2; missing=1
    fi
done
[[ $missing -eq 0 ]] || { echo "figure sync incomplete" >&2; exit 1; }

echo "ok: 7 figures regenerated and synced to planA-20261113/figures/"
ls -l "$DEST"/*.svg
