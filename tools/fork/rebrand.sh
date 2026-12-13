#!/usr/bin/env bash
# Rebrand an upstream hass.tibber_prices checkout to energy_price_planner.
# Usage: tools/fork/rebrand.sh <repo-dir>   (run on a clean checkout of an upstream tag)
set -euo pipefail
cd "$1"
# upstream renamed scripts/ to script/ in v1.0; take whichever exists
code_dirs=$(for d in custom_components tests scripts script; do [ -d "$d" ] && echo "$d"; done)
files=$(grep -rlI -e tibber_prices -e tibber-prices -e "Tibber Prices" \
  $code_dirs .gitignore hacs.json pyproject.toml schemas examples config 2>/dev/null || true)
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
find $code_dirs -depth \( -name "*tibber_prices*" -o -name "*tibber-prices*" \) | while read -r p; do
  n="$(dirname "$p")/$(basename "$p" | sed -e 's/tibber_prices/energy_price_planner/g' -e 's/tibber-prices/energy-price-planner/g')"
  git mv "$p" "$n"
done
# the module rename changes import order; let ruff re-sort if available
if command -v ruff >/dev/null; then ruff check --select I --fix -q $code_dirs || true; fi
# user-visible texts: the price source is Nord Pool, not Tibber (identifiers like TibberPrices* stay)
for f in custom_components/energy_price_planner/translations/*.json \
         custom_components/energy_price_planner/custom_translations/*.json \
         custom_components/energy_price_planner/frontend/cards/strings.js \
         custom_components/energy_price_planner/services.yaml \
         $(find custom_components/energy_price_planner/blueprints -name "*.yaml" 2>/dev/null); do
  [ -f "$f" ] || continue
  perl -pi -e "s/(?<![A-Za-mo-z])Tibber(?=['’]s\b)/Nord Pool/g; s/(?<![A-Za-mo-z])Tibbers\b/Nord Pools/g; s/(?<![A-Za-mo-z])Tibber(?![A-Za-z])/Nord Pool/g" "$f"
done
