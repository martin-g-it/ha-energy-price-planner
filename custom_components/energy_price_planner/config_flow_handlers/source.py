"""
Price source configuration for the Nord Pool fork.

Used by the config flow (create an entry for one Nord Pool area + price type)
and the options flow (edit markup, energy tax and VAT afterwards).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import probatio as vol

from custom_components.energy_price_planner.api.client import (
    CONF_ENERGY_TAX,
    CONF_MARKUP,
    CONF_VAT_PERCENT,
    DEFAULT_ENERGY_TAX,
    DEFAULT_MARKUP,
    DEFAULT_VAT_PERCENT,
    NORDPOOL_DOMAIN,
    PRICE_TYPE_CONSUMPTION,
    PRICE_TYPE_FEED_IN,
    SOURCE_AREA,
    SOURCE_NORDPOOL_ENTRY,
    SOURCE_PRICE_TYPE,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from homeassistant.core import HomeAssistant

CONF_SOURCE = "source"  # "<nordpool entry id>|<area>"
CONF_NAME = "name"

PRICING_KEYS = (CONF_MARKUP, CONF_ENERGY_TAX, CONF_VAT_PERCENT)


def nordpool_sources(hass: HomeAssistant) -> list[SelectOptionDict]:
    """List every (Nord Pool entry, area) pair that is loaded."""
    options: list[SelectOptionDict] = []
    for entry in hass.config_entries.async_entries(NORDPOOL_DOMAIN):
        if entry.state is not ConfigEntryState.LOADED:
            continue
        currency = entry.data.get("currency", "")
        options.extend(
            SelectOptionDict(value=f"{entry.entry_id}|{area}", label=f"{entry.title} – {area} ({currency})")
            for area in entry.data.get("areas", [])
        )
    return options


def _price_number(minimum: float, maximum: float, step: float | str, unit: str) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(min=minimum, max=maximum, step=step, mode=NumberSelectorMode.BOX, unit_of_measurement=unit)
    )


def pricing_schema_fields(values: Mapping[str, Any]) -> dict:
    """Return schema fields for markup, energy tax and VAT."""
    return {
        vol.Required(CONF_MARKUP, default=float(values.get(CONF_MARKUP, DEFAULT_MARKUP))): _price_number(
            -1, 1, "any", "/kWh"
        ),
        vol.Required(CONF_ENERGY_TAX, default=float(values.get(CONF_ENERGY_TAX, DEFAULT_ENERGY_TAX))): _price_number(
            -1, 1, "any", "/kWh"
        ),
        vol.Required(CONF_VAT_PERCENT, default=float(values.get(CONF_VAT_PERCENT, DEFAULT_VAT_PERCENT))): _price_number(
            0, 50, 0.1, "%"
        ),
    }


def get_source_schema(hass: HomeAssistant, user_input: Mapping[str, Any] | None = None) -> vol.Schema:
    """Schema for the initial setup step."""
    values = user_input or {}
    sources = nordpool_sources(hass)
    fields: dict = {
        vol.Required(
            CONF_SOURCE, default=values.get(CONF_SOURCE, sources[0]["value"] if sources else vol.UNDEFINED)
        ): SelectSelector(SelectSelectorConfig(options=sources, mode=SelectSelectorMode.DROPDOWN)),
        vol.Required(SOURCE_PRICE_TYPE, default=values.get(SOURCE_PRICE_TYPE, PRICE_TYPE_CONSUMPTION)): SelectSelector(
            SelectSelectorConfig(
                options=[PRICE_TYPE_CONSUMPTION, PRICE_TYPE_FEED_IN],
                mode=SelectSelectorMode.LIST,
                translation_key="price_type",
            )
        ),
        vol.Optional(CONF_NAME, description={"suggested_value": values.get(CONF_NAME, "")}): TextSelector(),
    }
    fields.update(pricing_schema_fields(values))
    return vol.Schema(fields)


def get_pricing_schema(options: Mapping[str, Any]) -> vol.Schema:
    """Schema for the options step that edits the price parameters."""
    return vol.Schema(pricing_schema_fields(options))


def parse_source(user_input: Mapping[str, Any]) -> dict[str, Any]:
    """Turn the setup form into the entry's source dict."""
    entry_id, _, area = str(user_input[CONF_SOURCE]).partition("|")
    return {
        SOURCE_NORDPOOL_ENTRY: entry_id,
        SOURCE_AREA: area,
        SOURCE_PRICE_TYPE: user_input.get(SOURCE_PRICE_TYPE, PRICE_TYPE_CONSUMPTION),
    }


def make_home_id(source: Mapping[str, Any]) -> str:
    """Stable home id for a source (area + price type)."""
    return f"nordpool_{source[SOURCE_AREA]}_{source[SOURCE_PRICE_TYPE]}".lower()


def pricing_from_input(user_input: Mapping[str, Any]) -> dict[str, float]:
    """Extract the pricing parameters from a form."""
    return {key: float(user_input[key]) for key in PRICING_KEYS if key in user_input}
