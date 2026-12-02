/**
 * Fork (Energy Price Planner): the chart card with a second price curve.
 *
 * `compare_device_id` names another Energy Price Planner device (e.g. feed-in next to
 * consumption). Its prices are drawn as a dashed step line on the same price axis, with a dot
 * on the cursor, and the header shows both prices: ↓ the card's own (taken from the grid),
 * ↑ the compared one (delivered back) on the top line, for the slot pointed at or now at rest.
 * The chips stay those of the standard card.
 *
 * Kept in a subclass with three small hooks in chart-card.js (_extraParts gets `y`,
 * _extraScaleValues, and the registration), so upstream updates of the chart card merge cleanly.
 */

import { TibberPricesChartCard } from "./chart-card.js";
import { priceState, priceUnit, quarterSeries } from "./data.js";
import { homeEntities } from "./util.js";

const COMPARE_COLOR = "var(--energy-price-planner-compare-color, #2196f3)";

export class EnergyPricePlannerCompareChartCard extends TibberPricesChartCard {
  // The base card resolves its entities into this._entities (and re-renders when one of them
  // changes): the compared device's price sensor is added there, so its updates redraw too
  get _entities() {
    return this.__entities;
  }

  set _entities(found) {
    if (found && this._config && this._config.compare_device_id && this._hass) {
      const other = homeEntities(this._hass, { device_id: this._config.compare_device_id });
      this.__entities = other.price ? { ...found, compare_price: other.price } : found;
    } else {
      this.__entities = found;
    }
  }

  _collect(t) {
    const d = super._collect(t);
    if (!d) return d;
    const id = this._entities && this._entities.compare_price;
    const raw = id && this._hass.states[id];
    if (!raw) return d;
    const stateObj = priceState(this._hass, raw, this._priceSource());
    const { factor } = priceUnit(stateObj, this._config.price_unit);
    const series = quarterSeries(stateObj, factor);
    if (!series) return d;
    d.compare = { start: series.start, step: series.step, prices: series.prices };
    return d;
  }

  // The compared price over [from, to): the mean of its quarter hours, null where none is known
  _comparePrice(from, to) {
    const c = this._data && this._data.compare;
    if (!c) return null;
    let sum = 0;
    let count = 0;
    for (let time = from; time < to; time += c.step) {
      const value = c.prices[Math.round((time - c.start) / c.step)];
      if (typeof value !== "number") continue;
      sum += value;
      count += 1;
    }
    return count ? sum / count : null;
  }

  _extraScaleValues(from, to) {
    const c = this._data && this._data.compare;
    if (!c) return [];
    const values = [];
    for (let time = from; time < to; time += c.step) {
      const value = c.prices[Math.round((time - c.start) / c.step)];
      if (typeof value === "number") values.push(value);
    }
    return values;
  }

  _extraParts(args) {
    const parts = super._extraParts(args);
    const c = this._data && this._data.compare;
    if (!c || !args.y) return parts;
    const { x, y, from, to } = args;
    const slots = this._slots(from, to, this._resolution());
    let path = "";
    let open = false;
    for (const slot of slots) {
      const value = this._comparePrice(slot.start, slot.end);
      if (value === null) {
        open = false;
        continue;
      }
      const sx = Math.max(x(slot.start), x(from));
      const ex = Math.min(x(slot.end), x(to));
      path += open ? `V${y(value)}H${ex}` : `M${sx},${y(value)}H${ex}`;
      open = true;
    }
    if (path) {
      parts.over.push(
        `<path class="compare-line" d="${path}" style="fill:none;stroke:${COMPARE_COLOR};stroke-width:1.75;stroke-dasharray:5 3;stroke-linejoin:round"></path>`
      );
    }
    return parts;
  }

  _extraCursor(slot, cx) {
    const marks = super._extraCursor(slot, cx);
    const g = this._geo;
    const value = this._comparePrice(slot.start, slot.end);
    if (!g || value === null) return marks;
    return `${marks}<circle class="compare-dot" cx="${cx}" cy="${g.y(value)}" r="4" style="fill:${COMPARE_COLOR};stroke:var(--card-background-color, #fff);stroke-width:1.5"></circle>`;
  }

  // Not a chip: the header keeps the same chips as the standard card. The compared price of
  // the slot is remembered here and shown on the top line (see _morph)
  _extraChips(slot) {
    const chips = super._extraChips(slot);
    const g = this._geo;
    const value = this._comparePrice(slot.start, slot.end);
    this._compareShown = g && value !== null ? g.format(value) : null;
    this._compareRaw = value;
    return chips;
  }

  // The main price marked ↓ (taken from the grid) once a compared price is shown beside it
  _setReadout(when, price, chips = [], mark = "", dial = {}) {
    if (typeof price !== "number") this._compareShown = null;
    const compared = this._compareShown !== null && this._compareShown !== undefined;
    super._setReadout(when, price, chips, compared ? `↓${mark ? ` ${mark}` : ""}` : mark, dial);
  }

  // The compared price (↑) on the header's top line, after the time: the line with the price
  // and its chips stays exactly as in the standard card
  _morph(html) {
    const value = this._compareShown;
    if (value !== null && value !== undefined) {
      const name = this._compareName();
      const span = `<span class="compare-price" title="${name}" style="margin-left:10px;font-weight:500;white-space:nowrap;color:${COMPARE_COLOR}">↑ <span data-tween="compare" data-value="${this._compareRaw}">${value}</span></span>`;
      html = html.replace(/(<div class="when-line">)([\s\S]*?)(<\/div>)/, (_m, open, inner, close) => `${open}${inner}${span}${close}`);
    }
    super._morph(html);
  }

  _compareName() {
    const device = this._hass.devices && this._hass.devices[this._config.compare_device_id];
    return (device && (device.name_by_user || device.name)) || "";
  }
}
