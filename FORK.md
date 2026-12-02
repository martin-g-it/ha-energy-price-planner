# Energy Price Planner - fork notes

This repository is a fork of [jpawlowski/hass.tibber_prices](https://github.com/jpawlowski/hass.tibber_prices)
(MIT). All price analysis, period logic, sensors, services, blueprints and dashboard cards
come from upstream unchanged. Only the **price source** is different:

| | Upstream | This fork |
|---|---|---|
| Domain | `tibber_prices` | `energy_price_planner` (can run side by side) |
| Prices from | Tibber GraphQL API (account + token) | Home Assistant **Nord Pool** integration (any area/currency) |
| Consumer price | Tibber's total | `(market + markup + energy tax) × (1 + VAT %)` |
| Feed-in | - | separate entry with its own markup / energy tax / VAT |
| `level` | from Tibber | computed: total vs trailing 3-day average (Tibber's thresholds); near or below zero scaled by the spread |

## Setup

1. Add the Home Assistant **Nord Pool** integration (Settings → Devices & services).
2. Add **Energy Price Planner**, pick the Nord Pool area, price type (consumption or
   feed-in) and enter markup, energy tax and VAT. Add it again for the other type.
3. Change the parameters later via *Configure → 💶 Price parameters* (the entry reloads
   and all cached prices are recalculated).

## What changed versus upstream

- `api/client.py` - replaced by a Nord Pool backed client with the same interface.
- `config_flow_handlers/source.py` - new: setup form and price parameter form.
- `config_flow_handlers/user_flow.py` - `async_step_user` now asks for the Nord Pool source.
- `config_flow_handlers/options_flow.py` - extra menu item *Price parameters*.
- `__init__.py`, `const.py` - drop caches when price parameters change.
- `manifest.json`, translations - fork metadata and new strings; user-visible "Tibber" reads
  "Nord Pool" (applied by `tools/fork/rebrand.sh`).
- `frontend/cards/compare-chart.js` - chart card option `compare_device_id`: a second, dashed
  price line (e.g. feed-in next to consumption); the header shows ↓ own price and ↑ compared
  price for the slot under the cursor, or now. `chart-card.js` got two small hooks for it.
- `tests/test_fork_nordpool_source.py` - tests for the above.

## Versions

`<upstream major>.<upstream minor>.<fork number>`, e.g. `0.40.8` = based on upstream v0.40, eighth
fork release. Plain numbers (no `-suffix`), so the Marketplace treats every release as a normal
release. Releases up to v0.40.0-epp.7 used the older `-epp.N` suffix. The fork number keeps
counting after merging a new upstream version (e.g. `0.41.9`).

## Updating from upstream

Branch `upstream-rebranded` holds upstream with only the mechanical rename applied
(`tools/fork/rebrand.sh`). To take in a new upstream release:

```bash
git fetch upstream --tags
git checkout upstream-rebranded
git checkout <new-tag> -- .            # or: reset to the tag in a temp branch
tools/fork/rebrand.sh .
git commit -am "chore(fork): rebrand upstream <new-tag>"
git checkout main && git merge upstream-rebranded
pytest                                 # then release
```

Conflicts are normally limited to the files listed above. `README.md` is the fork's own
(upstream's is kept as `README.upstream.md`): on a conflict keep ours and copy upstream's
README into `README.upstream.md`. The icons in `brand/` and `images/` are the fork's own too.

## Status and transparency

- Built with AI assistance (Claude), reviewed by the repository owner.
- Automated tests: the full upstream suite passes, plus fork tests that run the config
  flow, setup and options flow against a simulated Nord Pool action.
- Real-world testing: in progress (Home Assistant 2026.11, area NL).
- Known limitations: metadata
  sensors that only Tibber provides (e.g. estimated annual consumption) stay unavailable.
- Maturity: **experimental**.
