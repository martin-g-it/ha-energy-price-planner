"""
Price source client backed by the Home Assistant Nord Pool integration (fork).

This replaces the upstream Tibber GraphQL client. It keeps the class name and the
public methods the rest of the integration calls, and returns data in the same
shape Tibber's API returned, so the coordinator, interval pool, period logic,
sensors and dashboard cards work unchanged:

- async_get_viewer_details()   -> a synthetic "viewer" with one home
- async_get_price_info()       -> intervals from day-before-yesterday to tomorrow
- async_get_price_info_range() -> intervals for an arbitrary historical range

Each interval is {"startsAt", "total", "energy", "tax", "level"}.

Prices come from the `nordpool.get_prices_for_date` action (currency per MWh).
The consumer price is computed from user parameters stored in the config entry:

    total  = (market + markup + energy_tax) * (1 + vat_percent / 100)
    energy = market                     (spot price excl. VAT, as Tibber reports it)
    tax    = total - energy             (markup, energy tax and all VAT)

The same formula serves feed-in (teruglevering): there the markup is usually
negative (feed-in costs) and the energy tax is usually 0.

`level` (VERY_CHEAP .. VERY_EXPENSIVE) is not provided by Nord Pool. It is
derived like Tibber documents it: the interval's total compared with the
trailing 3-day average of totals (<=60 % very cheap, <=90 % cheap,
<115 % normal, <140 % expensive, otherwise very expensive). For prices near
or below zero the deviation is scaled by the trailing spread instead (see
compute_level).
"""

import asyncio
from collections.abc import Callable
from datetime import date, datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from homeassistant.exceptions import HomeAssistantError, ServiceNotFound, ServiceValidationError
from homeassistant.util import dt as dt_util

from .exceptions import TibberPricesApiClientCommunicationError, TibberPricesApiClientError

if TYPE_CHECKING:
    import aiohttp

    from custom_components.energy_price_planner.coordinator.time_service import TibberPricesTimeService
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

NORDPOOL_DOMAIN = "nordpool"
NORDPOOL_SERVICE = "get_prices_for_date"

# Keys in entry.data["source"]
SOURCE_NORDPOOL_ENTRY = "nordpool_entry_id"
SOURCE_AREA = "area"
SOURCE_PRICE_TYPE = "price_type"
PRICE_TYPE_CONSUMPTION = "consumption"
PRICE_TYPE_FEED_IN = "feed_in"

# Keys in entry.options (editable via the options flow)
CONF_MARKUP = "source_markup"
CONF_ENERGY_TAX = "source_energy_tax"
CONF_VAT_PERCENT = "source_vat_percent"
DEFAULT_MARKUP = 0.0
DEFAULT_ENERGY_TAX = 0.0
DEFAULT_VAT_PERCENT = 21.0

# Level thresholds (share of trailing average), as documented by Tibber
LEVEL_TRAILING_DAYS = 3
_LEVEL_LIMITS = (
    (0.60, "VERY_CHEAP"),
    (0.90, "CHEAP"),
    (1.15, "NORMAL"),
    (1.40, "EXPENSIVE"),
)
_LEVEL_TOP = "VERY_EXPENSIVE"
# Below this absolute average (currency/kWh) ratios are meaningless (near-zero/negative)
_MIN_AVERAGE_FOR_RATIO = 0.01
# Share of the trailing spread used as the minimum scale (keeps Tibber parity on consumption:
# 99.8 % equal levels on NL data, 26 Nov - 3 Dec 2026)
_SPREAD_SHARE = 0.5


def extract_home_timezones(user_data: dict[str, Any]) -> dict[str, str]:
    """Return home_id -> timezone from user_data (module-level, as upstream v1.0)."""
    homes = ((user_data or {}).get("viewer") or {}).get("homes") or []
    return {home["id"]: home["timeZone"] for home in homes if home.get("id") and home.get("timeZone")}


def calculate_day_before_yesterday_midnight(home_timezone: str | None, now: datetime | None = None) -> datetime:
    """Return day-before-yesterday midnight (real time) in the home's timezone (`now` as upstream v1.1)."""
    now = now or dt_util.now()
    try:
        local = now.astimezone(ZoneInfo(home_timezone)) if home_timezone else dt_util.as_local(now)
    except KeyError, ValueError, OSError:
        local = dt_util.as_local(now)
    return (local - timedelta(days=2)).replace(hour=0, minute=0, second=0, microsecond=0)


def compute_total(
    market_kwh: float, markup: float, energy_tax: float, vat_percent: float
) -> tuple[float, float, float]:
    """Return (total, energy, tax) for one interval, all in currency/kWh."""
    vat = 1 + vat_percent / 100
    total = (market_kwh + markup + energy_tax) * vat
    energy = market_kwh
    return round(total, 6), round(energy, 6), round(total - energy, 6)


def compute_level(price: float, trailing_average: float | None, trailing_spread: float = 0.0) -> str:
    """
    Classify a price against the trailing average (Tibber's level semantics).

    Tibber compares price / average with 60 / 90 / 115 / 140 %. That equals comparing the
    deviation (price - average) / average with -40 / -10 / +15 / +40 %. Near zero (feed-in
    without net metering) or below it, dividing by the average explodes, so the deviation is
    divided by the larger of the average and half the trailing spread (P90 - P10). Where the
    average is above that (consumption prices) this is exactly Tibber's ratio.
    """
    if trailing_average is None:
        return "NORMAL"
    scale = max(trailing_average, _SPREAD_SHARE * trailing_spread, _MIN_AVERAGE_FOR_RATIO)
    ratio = 1 + (price - trailing_average) / scale
    for limit, level in _LEVEL_LIMITS:
        inclusive = level in ("VERY_CHEAP", "CHEAP")
        if (ratio <= limit) if inclusive else (ratio < limit):
            return level
    return _LEVEL_TOP


def _spread(values: list[float]) -> float:
    """P90 - P10 of a list of prices (0 for fewer than two)."""
    if len(values) < 2:
        return 0.0
    ordered = sorted(values)
    last = len(ordered) - 1
    return ordered[round(last * 0.9)] - ordered[round(last * 0.1)]


class TibberPricesApiClient:
    """Nord Pool backed price client with the upstream client's interface."""

    def __init__(
        self,
        access_token: str = "",
        session: aiohttp.ClientSession | None = None,
        version: str = "",
        *,
        user_agent: str = "",
        now: Callable[[], datetime] | None = None,
        hass: HomeAssistant | None = None,
        entry: ConfigEntry | None = None,
        source: dict[str, Any] | None = None,
    ) -> None:
        """
        Initialize the client.

        Args:
            access_token: Unused (kept for interface compatibility).
            session: Unused (kept for interface compatibility).
            version: Integration version (informational).
            user_agent: Unused (upstream v1.1 passes it instead of version).
            now: Real-time clock (upstream v1.1); defaults to dt_util.now.
            hass: Home Assistant instance (required to call Nord Pool).
            entry: Config entry; source and pricing parameters are read from it.
            source: Source settings when no entry exists yet (config flow).

        """
        del access_token, session
        self._version = version or user_agent
        self._now = now or dt_util.now
        self._hass = hass
        self._entry = entry
        self._source = dict(source or (entry.data.get("source", {}) if entry else {}))
        self.time: TibberPricesTimeService | None = None  # set by the coordinator
        # Market prices per local date: list of (start_utc, end_utc, price_per_kwh)
        self._market_cache: dict[date, list[tuple[datetime, datetime, float]]] = {}
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------ settings

    @property
    def hass(self) -> HomeAssistant:
        """Return hass or raise."""
        if self._hass is None:
            msg = "Home Assistant instance not available to the price client"
            raise TibberPricesApiClientError(msg)
        return self._hass

    def _nordpool_entry(self) -> ConfigEntry:
        entry_id = self._source.get(SOURCE_NORDPOOL_ENTRY)
        entry = self.hass.config_entries.async_get_entry(entry_id) if entry_id else None
        if entry is None or entry.domain != NORDPOOL_DOMAIN:
            msg = "The Nord Pool integration this source uses is not configured (anymore)"
            raise TibberPricesApiClientCommunicationError(msg)
        return entry

    @property
    def area(self) -> str:
        """Return the Nord Pool delivery area (e.g. NL)."""
        return str(self._source.get(SOURCE_AREA, ""))

    def currency(self) -> str:
        """Return the currency of the Nord Pool entry (e.g. EUR)."""
        try:
            return str(self._nordpool_entry().data.get("currency") or "EUR")
        except TibberPricesApiClientError:
            return "EUR"

    def _pricing(self) -> tuple[float, float, float]:
        options = self._entry.options if self._entry else self._source
        return (
            float(options.get(CONF_MARKUP, DEFAULT_MARKUP)),
            float(options.get(CONF_ENERGY_TAX, DEFAULT_ENERGY_TAX)),
            float(options.get(CONF_VAT_PERCENT, DEFAULT_VAT_PERCENT)),
        )

    def _timezone(self) -> ZoneInfo:
        return ZoneInfo(self.hass.config.time_zone)

    # ------------------------------------------------------------------ viewer

    def build_home(self, home_id: str, name: str) -> dict[str, Any]:
        """Return a Tibber-shaped home dict for this source."""
        price_type = self._source.get(SOURCE_PRICE_TYPE, PRICE_TYPE_CONSUMPTION)
        return {
            "id": home_id,
            "type": "HOUSE",
            "appNickname": name,
            "appAvatar": None,
            "size": None,
            "timeZone": self.hass.config.time_zone,
            "mainFuseSize": None,
            "numberOfResidents": None,
            "primaryHeatingSource": None,
            "hasVentilationSystem": None,
            "address": {
                "address1": name,
                "address2": None,
                "address3": None,
                "postalCode": None,
                "city": None,
                "country": self.hass.config.country,
                "latitude": None,
                "longitude": None,
            },
            "owner": None,
            "meteringPointData": {
                "consumptionEan": None,
                "gridCompany": "Nord Pool",
                "gridAreaCode": self.area,
                "priceAreaCode": self.area,
                "productionEan": None,
                "energyTaxType": price_type,
                "vatType": None,
                "estimatedAnnualConsumption": None,
            },
            "currentSubscription": {
                "id": f"nordpool_{home_id}",
                "status": "running",
                "validFrom": "2020-01-01T00:00:00+00:00",
                "validTo": None,
                "priceInfo": {"current": {"currency": self.currency()}},
            },
            "features": {"realTimeConsumptionEnabled": False},
        }

    async def async_get_viewer_details(self) -> dict[str, Any]:
        """Return a synthetic Tibber-style viewer with this source's single home."""
        self._nordpool_entry()  # raises if Nord Pool is gone
        home_id = self._entry.data.get("home_id") if self._entry else self._source.get("home_id", "")
        name = self._entry.title if self._entry else self._source.get("name", self.area)
        return {
            "viewer": {
                "userId": "nordpool",
                "name": "Nord Pool",
                "login": "nordpool",
                "accountType": ["nordpool"],
                "homes": [self.build_home(str(home_id), str(name))],
            }
        }

    # ------------------------------------------------------------------ market data

    async def _fetch_market_day(self, day: date) -> list[tuple[datetime, datetime, float]]:
        """Fetch one delivery day from Nord Pool (currency/kWh); [] if not published."""
        nordpool = self._nordpool_entry()
        try:
            response = await self.hass.services.async_call(
                NORDPOOL_DOMAIN,
                NORDPOOL_SERVICE,
                {"config_entry": nordpool.entry_id, "date": day.isoformat(), "areas": [self.area]},
                blocking=True,
                return_response=True,
            )
        except ServiceValidationError as err:
            # Nord Pool raises a validation error when a day has no data (yet)
            _LOGGER.debug("No Nord Pool prices for %s %s: %s", self.area, day, err)
            return []
        except ServiceNotFound as err:
            msg = "Nord Pool integration is not loaded"
            raise TibberPricesApiClientCommunicationError(msg) from err
        except HomeAssistantError as err:
            msg = f"Nord Pool request for {day} failed: {err}"
            raise TibberPricesApiClientCommunicationError(msg) from err

        rows = (response or {}).get(self.area) or []
        result: list[tuple[datetime, datetime, float]] = []
        for row in rows:
            start = dt_util.parse_datetime(str(row.get("start")))
            end = dt_util.parse_datetime(str(row.get("end")))
            price = row.get("price")
            if start is None or end is None or price is None:
                continue
            result.append((dt_util.as_utc(start), dt_util.as_utc(end), float(price) / 1000))
        result.sort(key=lambda item: item[0])
        return result

    async def _market_days(self, days: list[date]) -> list[tuple[datetime, datetime, float]]:
        """Return market prices for the given local dates, using a cache for past days."""
        today = dt_util.now(self._timezone()).date()
        out: list[tuple[datetime, datetime, float]] = []
        async with self._lock:
            for day in sorted(set(days)):
                cached = self._market_cache.get(day)
                if cached is None or day >= today:
                    fetched = await self._fetch_market_day(day)
                    if fetched or cached is None:
                        cached = fetched
                    if cached and day < today:
                        self._market_cache[day] = cached
                out.extend(cached or [])
            # keep the cache small
            for day in [d for d in self._market_cache if d < today - timedelta(days=40)]:
                del self._market_cache[day]
        return out

    def _to_intervals(
        self,
        market: list[tuple[datetime, datetime, float]],
        start: datetime,
        end: datetime,
    ) -> list[dict[str, Any]]:
        """Convert market rows to Tibber intervals for [start, end), with levels."""
        markup, energy_tax, vat_percent = self._pricing()
        tz = self._timezone()
        priced = [(s, e, *compute_total(p, markup, energy_tax, vat_percent)) for s, e, p in market]
        intervals: list[dict[str, Any]] = []
        window = timedelta(days=LEVEL_TRAILING_DAYS)
        lo = 0
        running_sum = 0.0
        running_minutes = 0.0
        for idx, (s, _e, total, energy, tax) in enumerate(priced):
            # trailing time-weighted average of totals over [s - window, s)
            if idx > 0:
                prev_s, prev_e, prev_total, *_ = priced[idx - 1]
                minutes = (prev_e - prev_s).total_seconds() / 60
                running_sum += prev_total * minutes
                running_minutes += minutes
            while lo < idx and priced[lo][0] < s - window:
                old_s, old_e, old_total, *_ = priced[lo]
                minutes = (old_e - old_s).total_seconds() / 60
                running_sum -= old_total * minutes
                running_minutes -= minutes
                lo += 1
            if not start <= s < end:
                continue
            trailing = running_sum / running_minutes if running_minutes >= 24 * 60 else None
            if trailing is None:
                # Not enough history: compare with the day's own prices
                window_totals = [
                    t for (ss, _, t, *_rest) in priced if ss.astimezone(tz).date() == s.astimezone(tz).date()
                ]
                trailing = sum(window_totals) / len(window_totals) if window_totals else None
            else:
                window_totals = [item[2] for item in priced[lo:idx]]
            intervals.append(
                {
                    "startsAt": s.astimezone(tz).isoformat(timespec="milliseconds"),
                    "total": total,
                    "energy": energy,
                    "tax": tax,
                    "level": compute_level(total, trailing, _spread(window_totals)),
                }
            )
        return intervals

    async def _intervals_for(self, start: datetime, end: datetime) -> list[dict[str, Any]]:
        tz = self._timezone()
        first_day = (start.astimezone(tz) - timedelta(days=LEVEL_TRAILING_DAYS)).date()
        last_day = (end.astimezone(tz) - timedelta(microseconds=1)).date()
        days = [first_day + timedelta(days=n) for n in range((last_day - first_day).days + 1)]
        market = await self._market_days(days)
        return self._to_intervals(market, start, end)

    # ------------------------------------------------------------------ public API

    async def async_get_price_info(self, home_id: str, user_data: dict[str, Any]) -> dict:
        """Return intervals from day-before-yesterday midnight through tomorrow."""
        if not home_id:
            msg = "Home ID is required"
            raise TibberPricesApiClientError(msg)
        tz_name = self._extract_home_timezones(user_data).get(home_id)
        start = self._calculate_day_before_yesterday_midnight(tz_name)
        end = start + timedelta(days=4)
        return {"home_id": home_id, "price_info": await self._intervals_for(start, end)}

    async def async_get_price_info_range(
        self,
        home_id: str,
        user_data: dict[str, Any],
        start_time: datetime,
        end_time: datetime,
    ) -> dict:
        """Return intervals for [start_time, end_time)."""
        if not user_data:
            msg = "User data required for timezone-aware price fetching - fetch user data first"
            raise TibberPricesApiClientError(msg)
        if not home_id:
            msg = "Home ID is required"
            raise TibberPricesApiClientError(msg)
        if start_time >= end_time:
            msg = f"Invalid time range: start_time ({start_time}) must be before end_time ({end_time})"
            raise TibberPricesApiClientError(msg)
        return {"home_id": home_id, "price_info": await self._intervals_for(start_time, end_time)}

    # ------------------------------------------------------------------ helpers used by routing

    def _extract_home_timezones(self, user_data: dict[str, Any]) -> dict[str, str]:
        """Return home_id -> timezone from user_data."""
        return extract_home_timezones(user_data)

    def day_before_yesterday_midnight(self, home_timezone: str | None) -> datetime:
        """Return where the recent-price window starts for a home, by the client's clock (upstream v1.1)."""
        return calculate_day_before_yesterday_midnight(home_timezone, self._now())

    def _calculate_day_before_yesterday_midnight(self, home_timezone: str | None) -> datetime:
        """Return day-before-yesterday midnight (real time) in the home's timezone."""
        return self.day_before_yesterday_midnight(home_timezone)
