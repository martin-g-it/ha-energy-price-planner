/**
 * Fork (Energy Price Planner): the chart card with a second price curve.
 *
 * `compare_device_id` names another Energy Price Planner device (e.g. feed-in next to
 * consumption). Its prices are drawn as a dashed step line on the same price axis, with a dot
 * on the cursor, and the header shows both prices: ↓ the card's own (taken from the grid),
 * ↑ the compared one (delivered back) on the top line, for the slot pointed at or now at rest.
 * The chips stay those of the standard card.
 *
 * Two buttons at the top right (`series_toggle: false` leaves them out) show or hide each line:
 * import (the card's own prices) and export (the compared ones). The axis fits the lines shown,
 * one always stays, and the choice is remembered per browser and card.
 *
 * Kept in a subclass with small hooks in chart-card.js (_extraParts gets `y`, _extraScaleValues,
 * _scaleOf, and the registration), so upstream updates of the chart card merge cleanly.
 */

import { TibberPricesChartCard, hashText } from "./chart-card.js";
import { priceState, priceUnit, quarterSeries } from "./data.js";
import { LEVEL_STEPS, homeEntities, storeValue, storedValue } from "./util.js";

const COMPARE_COLOR = "var(--energy-price-planner-compare-color, #2196f3)";

const SERIES_STRINGS = {
  en: { group: "Lines", import: "Import", export: "Export", show: "Show the {line} line", hide: "Hide the {line} line" },
  nl: { group: "Lijnen", import: "Afname", export: "Teruglevering", show: "Lijn {line} tonen", hide: "Lijn {line} verbergen" },
  de: { group: "Linien", import: "Bezug", export: "Einspeisung", show: "Linie {line} einblenden", hide: "Linie {line} ausblenden" },
  nb: { group: "Linjer", import: "Import", export: "Eksport", show: "Vis linjen {line}", hide: "Skjul linjen {line}" },
  sv: { group: "Linjer", import: "Import", export: "Export", show: "Visa linjen {line}", hide: "Dölj linjen {line}" },
};

// What the import line draws, hidden with it: its area, line, the day before, the day's low and
// high, the average line with its number, and the cursor's marks on it
const SERIES_STYLE = `
  .series-toggles { flex: none; display: flex; gap: 6px; }
  .readout:has(> .to-now[hidden]) .value-line { margin-right: calc(-1 * var(--series-room, 0px)); }
  .series-toggle { box-sizing: border-box; gap: 6px; font-family: inherit; cursor: pointer; color: var(--toggle-text);
                   border: 1px solid var(--toggle-edge); background: var(--toggle-fill); }
  .series-toggle.import { --toggle-text: var(--primary-text-color);
                          --toggle-edge: color-mix(in srgb, var(--primary-text-color) 35%, transparent);
                          --toggle-fill: color-mix(in srgb, var(--primary-text-color) 8%, transparent); }
  .series-toggle.export { --toggle-text: ${COMPARE_COLOR}; --toggle-edge: color-mix(in srgb, ${COMPARE_COLOR} 55%, transparent);
                          --toggle-fill: color-mix(in srgb, ${COMPARE_COLOR} 14%, transparent); }
  .series-toggle[aria-pressed="false"] { --toggle-text: var(--secondary-text-color);
                                          --toggle-edge: var(--divider-color, rgba(127, 127, 127, 0.3)); --toggle-fill: transparent; }
  .series-toggle[aria-pressed="false"] span { text-decoration: line-through; }
  .series-toggle[aria-pressed="false"] line { stroke: currentColor; }
  .series-toggle:focus-visible { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 2px; }
  .chip.series-toggle svg { width: 16px; height: 8px; fill: none; }
  @container chart (max-width: 460px) { .chip.series-toggle { padding: 0 8px; } .series-toggle span { display: none; } }
  ha-card.import-hidden .plot path[style*="url(#fill-"], ha-card.import-hidden .plot path[style*="url(#avg-fill-"],
  ha-card.import-hidden .plot .line, ha-card.import-hidden .plot .previous, ha-card.import-hidden .plot .extreme-dot,
  ha-card.import-hidden .plot .extreme-label, ha-card.import-hidden .plot .reference,
  ha-card.import-hidden .plot .reference-label, ha-card.import-hidden .plot .cursor-band,
  ha-card.import-hidden .plot .cursor-halo, ha-card.import-hidden .plot .cursor-dot,
  ha-card.import-hidden .plot .cursor-line, ha-card.import-hidden .plot .cursor-previous { display: none; }
`;

export class EnergyPricePlannerCompareChartCard extends TibberPricesChartCard {
  // (Before the base card's, which may draw already: beside its view and style, by the same key)
  setConfig(config) {
    this._seriesKey = `energy-price-planner-chart:${hashText(JSON.stringify(config))}:series`;
    const stored = storedValue(this._seriesKey);
    this._series = { import: stored !== "export", export: stored !== "import" };
    super.setConfig(config);
  }

  _build() {
    super._build();
    const root = this.shadowRoot;
    root.querySelector("style").textContent += SERIES_STYLE;
    const group = document.createElement("span");
    group.className = "series-toggles";
    group.setAttribute("role", "group");
    group.hidden = true;
    group.addEventListener("click", (ev) => {
      const button = ev.target.closest("button[data-series]");
      if (button) this._toggleSeries(button.dataset.series);
    });
    root.querySelector(".readout .head-action").before(group);
    this._els.series = group;
  }

  _render() {
    super._render();
    if (!this._els || !this._els.series) return;
    this._renderSeries();
    const room = this._els.series.hidden ? "0px" : `${this._els.series.offsetWidth + 8}px`;
    if (this._data && room !== this._els.readout.style.getPropertyValue("--series-room")) this._draw();
  }

  // The buttons take room beside the time only: the line with the price and its chips reaches
  // under them (see SERIES_STYLE), so the chips keep their text
  _draw() {
    const group = this._els && this._els.series;
    if (group) this._els.readout.style.setProperty("--series-room", group.hidden ? "0px" : `${group.offsetWidth + 8}px`);
    super._draw();
  }

  // The buttons only with a compared line to switch, and not turned off
  _seriesOffered() {
    return Boolean(this._config.series_toggle !== false && this._data && this._data.compare);
  }

  _importShown() {
    return !this._seriesOffered() || this._series.import;
  }

  _exportShown() {
    return !this._seriesOffered() || this._series.export;
  }

  // One line always stays: hiding the last one shown shows the other instead
  _toggleSeries(line) {
    const other = line === "import" ? "export" : "import";
    if (this._series[line] && !this._series[other]) this._series = { [line]: false, [other]: true };
    else this._series = { ...this._series, [line]: !this._series[line] };
    storeValue(this._seriesKey, this._series.import && this._series.export ? "both" : this._series.import ? "import" : "export");
    this._renderSeries();
    if (this._data) this._draw();
    else this._els.readout.style.removeProperty("--series-room");
  }

  _renderSeries() {
    const group = this._els.series;
    const offered = this._seriesOffered();
    group.hidden = !offered;
    this.shadowRoot.querySelector("ha-card").classList.toggle("import-hidden", !this._importShown());
    if (!offered) {
      group.innerHTML = "";
      return;
    }
    const s = SERIES_STRINGS[(this._hass.language || "en").split("-")[0]] || SERIES_STRINGS.en;
    group.setAttribute("aria-label", s.group);
    const colors = this._colors().line;
    const stops = LEVEL_STEPS.map(
      (level, i) => `<stop offset="${i / (LEVEL_STEPS.length - 1)}" style="stop-color:${colors[level]}"></stop>`
    ).join("");
    const swatches = {
      import: `<defs><linearGradient id="series-import" gradientUnits="userSpaceOnUse" x1="1" y1="0" x2="15" y2="0">${stops}</linearGradient></defs><line x1="1" y1="4" x2="15" y2="4" stroke="url(#series-import)" stroke-width="2.4" stroke-linecap="round"></line>`,
      export: `<line x1="1" y1="4" x2="15" y2="4" stroke="currentColor" stroke-width="2" stroke-dasharray="3 2.5" stroke-linecap="round"></line>`,
    };
    group.innerHTML = ["import", "export"]
      .map((line) => {
        const shown = this._series[line];
        const title = (shown ? s.hide : s.show).replace("{line}", s[line]);
        return `<button type="button" class="chip series-toggle ${line}" data-series="${line}" aria-pressed="${shown}" aria-label="${s[line]}" title="${title}"><svg viewBox="0 0 16 8" aria-hidden="true">${swatches[line]}</svg><span>${s[line]}</span></button>`;
      })
      .join("");
  }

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
    const stateObj = priceState(raw, this._priceSource());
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
    if (!c || !this._exportShown()) return [];
    const values = [];
    for (let time = from; time < to; time += c.step) {
      const value = c.prices[Math.round((time - c.start) / c.step)];
      if (typeof value === "number") values.push(value);
    }
    return values;
  }

  // With the import line hidden the axis fits the export line alone
  _scaleOf(own, extra) {
    return this._importShown() || !extra.length ? super._scaleOf(own, extra) : extra;
  }

  _extraParts(args) {
    const parts = super._extraParts(args);
    const c = this._data && this._data.compare;
    if (!c || !args.y || !this._exportShown()) return parts;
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
    const value = this._exportShown() ? this._comparePrice(slot.start, slot.end) : null;
    if (!g || value === null) return marks;
    return `${marks}<circle class="compare-dot" cx="${cx}" cy="${g.y(value)}" r="4" style="fill:${COMPARE_COLOR};stroke:var(--card-background-color, #fff);stroke-width:1.5"></circle>`;
  }

  // Not a chip: the header keeps the same chips as the standard card. The compared price of
  // the slot is remembered here and shown on the top line (see _morph)
  _extraChips(slot) {
    const chips = super._extraChips(slot);
    const g = this._geo;
    const value = this._exportShown() ? this._comparePrice(slot.start, slot.end) : null;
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
