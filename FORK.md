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
- `config_flow_handler/source.py` - new: setup form and price parameter form.
- `config_flow_handler/user_flow.py` - `async_step_user` now asks for the Nord Pool source.
- `config_flow_handler/options_flow.py` - extra menu item *Price parameters*.
- `__init__.py` - an entry with a Nord Pool source needs no access token.
- `__init__.py`, `const.py` - drop caches when price parameters change.
- `manifest.json`, translations - fork metadata and new strings; user-visible "Tibber" reads
  "Nord Pool" (applied by `tools/fork/rebrand.sh`).
- `frontend/cards/compare-chart.js` - chart card option `compare_device_id`: a second, dashed
  price line (e.g. feed-in next to consumption); the header shows ↓ own price and ↑ compared
  price for the slot under the cursor, or now. Buttons *Import* / *Export* show or hide each
  line (`series_toggle: false` leaves them out). `chart-card.js` got small hooks for it
  (`_extraScaleValues`, `_scaleOf`, `y` for `_extraParts`).
- `tests/test_fork_nordpool_source.py` - tests for the above.

## Versions

`<upstream version>.<fork number>`, e.g. `1.0.0.1` = based on upstream v1.0.0, first fork
release on it. The fork number starts at 1 again for every new upstream version. Plain numbers
(no `-suffix`), so the Marketplace treats every release as a normal release.

Older schemes: `0.40.8`/`0.40.9` (`<upstream major>.<upstream minor>.<fork number>`) and
`v0.40.0-epp.N` before that.

## Updating from upstream

Branch `upstream-rebranded` holds upstream with only the mechanical rename applied
(`tools/fork/rebrand.sh`). To take in a new upstream release:

```bash
git fetch upstream --tags
git checkout upstream-rebranded
git rm -rq . && git checkout <new-tag> -- .   # whole tree, so files upstream dropped go too
git show main:tools/fork/rebrand.sh > /tmp/rebrand.sh   # upstream's tree has no tools/fork/
bash /tmp/rebrand.sh .
git commit -am "chore(fork): rebrand upstream <new-tag>"
git checkout main && git merge upstream-rebranded
pytest                                 # then release
```

Conflicts are normally limited to the files listed above. Upstream tests that drive the Tibber
API client (the `mock_api` fixture) or the Tibber token flows are skipped by the fork-only
`conftest.py` in the repository root, so upstream test files stay unchanged. `README.md` is the fork's own
(upstream's is kept as `README.upstream.md`): on a conflict keep ours and copy upstream's
README into `README.upstream.md`. The icons in `brand/` and `images/` are the fork's own too.

## Status and transparency

- Built with AI assistance (Claude), reviewed by the repository owner.
- Automated tests: the full upstream suite passes, plus fork tests that run the config
  flow, setup and options flow against a simulated Nord Pool action.
- Real-world testing: in use since 0.40 (Home Assistant 2026.11 and 2026.12, area NL).
- Known limitations: metadata
  sensors that only Tibber provides (e.g. estimated annual consumption) stay unavailable.
- Maturity: **experimental**.
