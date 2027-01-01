<p align="center"><img src="images/icon.svg" alt="" width="128"></p>

<h1 align="center">Energy Price Planner</h1>
<p align="center"><em>Plan with day-ahead prices · buy &amp; feed-in</em></p>

Plan your electricity use around **day-ahead quarter-hour prices** from the Home Assistant
**Nord Pool** integration - for what you **buy** and for what you **feed in**.

Energy Price Planner turns the raw Nord Pool market price into *your* price -
`(market price + markup + energy tax) × (1 + VAT)` - and gives you 100+ sensors, best and peak
price periods, forecasts, trends, scheduling actions, blueprints and dashboard cards on top of it.

> This is a fork of the excellent [Tibber Prices & Planning](https://github.com/jpawlowski/hass.tibber_prices)
> by @jpawlowski (MIT). All analysis, sensors, services, blueprints and cards come from there;
> only the price source differs. See [FORK.md](FORK.md) for what changed.
> Not affiliated with Nord Pool or Tibber.

## Why

- **Any supplier, any Nord Pool area** - no supplier account or API token needed.
- **Your own tariff** - markup, energy tax and VAT per entry, editable at any time.
- **Consumption and feed-in** - add the integration twice. With net metering (*salderen*) ending
  in the Netherlands on 1 January 2027, the feed-in price matters as much as the price you pay.
- **Compare both in one chart** - the chart card draws a second (dashed) curve with
  `compare_device_id` and shows ↓ buy and ↑ feed-in price for the moment you point at. Two
  buttons (*Import* / *Export*) show or hide each line; the price axis fits the lines shown.

## Installation

1. Add the core **Nord Pool** integration (Settings → Devices & services) for your area.
2. Marketplace (or HACS) → ⋮ → *Custom repositories* → `https://github.com/martin-g-it/ha-energy-price-planner`,
   type *Integration* → install **Energy Price Planner** → restart Home Assistant.
3. Settings → Devices & services → *Add integration* → **Energy Price Planner**:
   pick the Nord Pool area, *Consumption* or *Feed-in*, and enter markup, energy tax and VAT.
4. Add it once more for the other price type if you feed in.

Change the parameters later via *Configure → 💶 Price parameters*.

### Example (Netherlands, 2026)

| | Markup | Energy tax | VAT |
|---|---|---|---|
| Consumption | your supplier's markup per kWh | 0.09161 | 21 % |
| Feed-in until 31-12-2026 (net metering) | 0 | 0.09161 | 21 % |
| Feed-in from 1-1-2027 | selling bonus on top, if any (usually 0) | 0 | 21 % |

Amounts in €/kWh excluding VAT.

## Dashboard card with buy and feed-in

```yaml
type: custom:energy-price-planner-chart-card
device_id: <consumption device>
compare_device_id: <feed-in device>
views: [outlook, today, tomorrow, two_days]
```

The *Import* and *Export* buttons at the top right show or hide each line (one always stays);
the choice is remembered per browser. `series_toggle: false` leaves the buttons out.

## Documentation

Sensors, actions, blueprints and cards work as in the original - see the
[upstream documentation](https://jpawlowski.github.io/hass.tibber_prices/) and
[README.upstream.md](README.upstream.md). Entity and card names use `energy_price_planner`
instead of `tibber_prices`.

## Status

Experimental. Built with AI assistance (Claude) and reviewed by the repository owner. The full
upstream test suite passes, plus tests for the Nord Pool source; prices and levels were checked
against Tibber's own data for the Netherlands (totals identical, levels 99.7 % equal).

<!-- ha-marketplace:exclude-start -->

## License

MIT - see [LICENSE](LICENSE). Original work © Julian Pawlowski.

<!-- ha-marketplace:exclude-end -->
