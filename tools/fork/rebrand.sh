#!/usr/bin/env bash
# Rebrand an upstream hass.tibber_prices checkout to energy_price_planner.
# Usage: tools/fork/rebrand.sh <repo-dir>   (run on a clean checkout of an upstream tag)
set -euo pipefail
cd "$1"
files=$(grep -rlI -e tibber_prices -e tibber-prices -e "Tibber Prices" \
  custom_components tests scripts .gitignore hacs.json pyproject.toml schemas examples config 2>/dev/null || true)
for f in $files; do
  sed -i \
    -e 's#jpawlowski\.github\.io/hass\.tibber_prices#@@UPSTREAMDOCS@@#g' \
    -e 's#owner=jpawlowski&repository=hass\.tibber_prices#owner=martin-g-it\&repository=ha-energy-price-planner#g' \
    -e 's#github\.com/jpawlowski/hass\.tibber_prices#github.com/martin-g-it/ha-energy-price-planner#g' \
    -e 's#tibber_prices#energy_price_planner#g' \
    -e 's#tibber-prices#energy-price-planner#g' \
    -e 's#Tibber Prices & Planning#Energy Price Planner#g' \
    -e 's#Tibber Prices#Energy Price Planner#g' \
    -e 's#@@UPSTREAMDOCS@@#jpawlowski.github.io/hass.tibber_prices#g' \
    "$f"
done
# rename files/dirs whose names contain the old identifiers (deepest first)
find custom_components tests scripts -depth \( -name "*tibber_prices*" -o -name "*tibber-prices*" \) | while read -r p; do
  n="$(dirname "$p")/$(basename "$p" | sed -e 's/tibber_prices/energy_price_planner/g' -e 's/tibber-prices/energy-price-planner/g')"
  git mv "$p" "$n"
done
# the module rename changes import order; let ruff re-sort if available
command -v ruff >/dev/null && ruff check --select I --fix -q custom_components tests scripts || true
