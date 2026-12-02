"""Tests for the Nord Pool price source (fork)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.energy_price_planner.api.client import (
    CONF_ENERGY_TAX,
    CONF_MARKUP,
    CONF_VAT_PERCENT,
    TibberPricesApiClient,
    compute_level,
    compute_total,
)
from custom_components.energy_price_planner.const import DOMAIN
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util

AMS = ZoneInfo("Europe/Amsterdam")


# --------------------------------------------------------------------------- pure functions


@pytest.mark.unit
def test_compute_total_consumption() -> None:
    """(market + markup + tax) * (1 + vat)."""
    total, energy, tax = compute_total(0.10, 0.02, 0.10, 21)
    assert total == pytest.approx(0.2662)
    assert energy == pytest.approx(0.10)
    assert tax == pytest.approx(0.1662)


@pytest.mark.unit
def test_compute_total_feed_in_negative_markup() -> None:
    """Feed-in: negative fee, no energy tax."""
    total, _, _ = compute_total(0.10, -0.02, 0.0, 21)
    assert total == pytest.approx(0.0968)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("price", "average", "spread", "level"),
    [
        (0.5, 1.0, 0.2, "VERY_CHEAP"),
        (0.6, 1.0, 0.2, "VERY_CHEAP"),
        (0.8, 1.0, 0.2, "CHEAP"),
        (1.0, 1.0, 0.2, "NORMAL"),
        (1.2, 1.0, 0.2, "EXPENSIVE"),
        (1.5, 1.0, 0.2, "VERY_EXPENSIVE"),
        (0.0, None, 0.0, "NORMAL"),
        # feed-in near zero: the spread (here 0.20, half of it) scales the deviation, not the average
        (0.025, 0.03, 0.20, "NORMAL"),
        (-0.03, 0.03, 0.20, "VERY_CHEAP"),
        (0.01, 0.03, 0.20, "CHEAP"),
        (0.06, 0.03, 0.20, "EXPENSIVE"),
        (0.09, 0.03, 0.20, "VERY_EXPENSIVE"),
        (-0.05, -0.02, 0.16, "CHEAP"),
    ],
)
def test_compute_level(price: float, average: float | None, spread: float, level: str) -> None:
    """Tibber's thresholds; near zero the deviation is scaled by the spread."""
    assert compute_level(price, average, spread) == level


# --------------------------------------------------------------------------- with a fake Nord Pool


def _day_prices(day: date, base: float) -> list[dict[str, Any]]:
    """96 quarter-hour rows (EUR/MWh) for a local day, cheap at night, expensive at 18:00."""
    start = datetime(day.year, day.month, day.day, tzinfo=AMS)
    rows = []
    for q in range(96):
        s = start + timedelta(minutes=15 * q)
        hour = q // 4
        price = base + (150 if 17 <= hour <= 19 else 0) - (60 if 2 <= hour <= 4 else 0)
        rows.append(
            {
                "start": dt_util.as_utc(s).isoformat(),
                "end": dt_util.as_utc(s + timedelta(minutes=15)).isoformat(),
                "price": price,
            }
        )
    return rows


@pytest.fixture
async def nordpool(hass: HomeAssistant) -> MockConfigEntry:
    """A loaded Nord Pool entry with a fake get_prices_for_date action."""
    await hass.config.async_update(time_zone="Europe/Amsterdam", country="NL")
    entry = MockConfigEntry(domain="nordpool", title="Nord Pool", data={"areas": ["NL"], "currency": "EUR"})
    entry.add_to_hass(hass)
    entry.mock_state(hass, ConfigEntryState.LOADED)
    tomorrow = dt_util.now(AMS).date() + timedelta(days=1)

    async def handler(call: ServiceCall) -> dict[str, Any]:
        day = date.fromisoformat(str(call.data["date"]))
        if day > tomorrow:
            raise ServiceValidationError("no data")
        return {"NL": _day_prices(day, 100.0)}

    hass.services.async_register("nordpool", "get_prices_for_date", handler, supports_response=SupportsResponse.ONLY)
    return entry


async def test_client_returns_tibber_shaped_intervals(hass: HomeAssistant, nordpool: MockConfigEntry) -> None:
    """Four days of quarter hours with totals from the parameters and levels."""
    source = {
        "nordpool_entry_id": nordpool.entry_id,
        "area": "NL",
        "price_type": "consumption",
        "home_id": "h",
        "name": "NL",
    }
    client = TibberPricesApiClient(
        hass=hass, source={**source, CONF_MARKUP: 0.02, CONF_ENERGY_TAX: 0.1, CONF_VAT_PERCENT: 21}
    )
    user_data = await client.async_get_viewer_details()
    home = user_data["viewer"]["homes"][0]
    assert home["currentSubscription"]["priceInfo"]["current"]["currency"] == "EUR"
    assert home["timeZone"] == "Europe/Amsterdam"

    result = await client.async_get_price_info("h", user_data)
    intervals = result["price_info"]
    assert len(intervals) == 4 * 96
    first = intervals[0]
    assert set(first) == {"startsAt", "total", "energy", "tax", "level"}
    assert datetime.fromisoformat(first["startsAt"]).hour == 0
    # 00:00 -> market 100 EUR/MWh = 0.10/kWh
    assert first["total"] == pytest.approx((0.10 + 0.02 + 0.1) * 1.21)
    levels = {i["level"] for i in intervals}
    assert {"CHEAP", "NORMAL"} <= levels
    evening = next(i for i in intervals if datetime.fromisoformat(i["startsAt"]).hour == 18)
    assert evening["level"] in ("EXPENSIVE", "VERY_EXPENSIVE")


async def test_client_range_filters(hass: HomeAssistant, nordpool: MockConfigEntry) -> None:
    """A historical range returns exactly the requested intervals."""
    client = TibberPricesApiClient(
        hass=hass, source={"nordpool_entry_id": nordpool.entry_id, "area": "NL", "price_type": "consumption"}
    )
    user_data = await client.async_get_viewer_details()
    start = datetime(2026, 11, 20, 12, 0, tzinfo=AMS)
    result = await client.async_get_price_info_range("x", user_data, start, start + timedelta(hours=2))
    assert len(result["price_info"]) == 8
    assert datetime.fromisoformat(result["price_info"][0]["startsAt"]) == start


async def test_config_flow_and_setup(
    hass: HomeAssistant, nordpool: MockConfigEntry, enable_custom_integrations: None
) -> None:
    """The config flow creates an entry that sets up and exposes a price sensor."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "source": f"{nordpool.entry_id}|NL",
            "price_type": "feed_in",
            "name": "",
            CONF_MARKUP: -0.02,
            CONF_ENERGY_TAX: 0.0,
            CONF_VAT_PERCENT: 21,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "NL Teruglevering"
    entry = result["result"]
    assert entry.options[CONF_MARKUP] == -0.02
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    states = [s for s in hass.states.async_all("sensor") if s.entity_id.startswith("sensor.nl_teruglevering")]
    assert states, "no sensors created"
    current = next(
        (s for s in states if s.entity_id.endswith("current_electricity_price") or "current" in s.entity_id), states[0]
    )
    assert current.state not in ("unknown", "unavailable")

    # Changing the price parameters reloads the entry with recalculated prices
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "source_pricing"})
    assert flow["step_id"] == "source_pricing"
    flow = await hass.config_entries.options.async_configure(
        flow["flow_id"], {CONF_MARKUP: -0.03, CONF_ENERGY_TAX: 0.0, CONF_VAT_PERCENT: 21}
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_MARKUP] == -0.03
    assert entry.state is ConfigEntryState.LOADED


async def test_config_flow_aborts_without_nordpool(hass: HomeAssistant, enable_custom_integrations: None) -> None:
    """Without a loaded Nord Pool entry there is nothing to pick."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_nordpool"
