"""Setup guide, settings page and the forms for areas and flights."""

from __future__ import annotations

from collections.abc import Mapping
import re
from typing import Any

from homeassistant.config_entries import (
    SOURCE_REAUTH,
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_LATITUDE, CONF_LOCATION, CONF_LONGITUDE, CONF_NAME, CONF_RADIUS
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    LocationSelector,
    LocationSelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
    TimeSelector,
)
import voluptuous as vol

from .api import AuthError, FlightSpotError, RateLimitedError, create_client
from .callsign import clean
from .const import (
    ADSB_FI,
    ADSB_LOL,
    CONF_API_KEY,
    CONF_CLIENT_ID,
    CONF_CLIENT_SECRET,
    CONF_DAYS,
    CONF_END,
    CONF_FIND_BY,
    CONF_FOLLOW,
    CONF_GROUND,
    CONF_INTERVAL,
    CONF_MAX_MINUTES,
    CONF_QUERY,
    CONF_ROUTES,
    CONF_SOURCE,
    CONF_START,
    CONF_ZOOM,
    DAYS,
    DEFAULT_INTERVAL,
    DEFAULT_MAX_MINUTES,
    DEFAULT_RADIUS_M,
    DEFAULT_ZOOM,
    DOMAIN,
    FIND_CALLSIGN,
    FIND_ICAO24,
    FIND_REGISTRATION,
    FOLLOW_ALWAYS,
    FOLLOW_DEFAULT,
    FOLLOW_MODES,
    FOLLOW_TIMES,
    ICON,
    LONGEST_MINUTES,
    MAX_INTERVAL,
    MAX_RADIUS_M,
    MAX_ZOOM,
    MIN_INTERVAL,
    MIN_RADIUS_M,
    MIN_ZOOM,
    OPENSKY,
    SOURCES,
    SUBENTRY_AREA,
    SUBENTRY_FLIGHT,
)


def _select(options: list[str], key: str, *, multiple: bool = False) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(options=options, translation_key=key, multiple=multiple, mode=SelectSelectorMode.LIST)
    )


PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
SOURCE_SCHEMA = vol.Schema({vol.Required(CONF_SOURCE, default=ADSB_FI): _select(list(SOURCES), "source")})
KEY_SCHEMA = vol.Schema({vol.Optional(CONF_API_KEY): PASSWORD})
OPENSKY_SCHEMA = vol.Schema({vol.Optional(CONF_CLIENT_ID): TextSelector(), vol.Optional(CONF_CLIENT_SECRET): PASSWORD})
TIMES_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_DAYS, default=DAYS): _select(DAYS, "days", multiple=True),
        vol.Required(CONF_START, default="07:00:00"): TimeSelector(),
        vol.Required(CONF_END, default="22:00:00"): TimeSelector(),
    }
)
INTERVAL = vol.All(
    NumberSelector(
        NumberSelectorConfig(min=MIN_INTERVAL, max=MAX_INTERVAL, unit_of_measurement="s", mode=NumberSelectorMode.BOX)
    ),
    vol.Coerce(int),
)
FOLLOW_OWN = {
    vol.Required(CONF_FOLLOW, default=FOLLOW_DEFAULT): _select([FOLLOW_DEFAULT, *FOLLOW_MODES], "follow_mode")
}
AREA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_NAME): TextSelector(),
        vol.Required(CONF_LOCATION): LocationSelector(LocationSelectorConfig(radius=True, icon=ICON)),
        vol.Required(CONF_INTERVAL, default=DEFAULT_INTERVAL): INTERVAL,
        vol.Required(CONF_GROUND, default=False): BooleanSelector(),
    }
)
FLIGHT_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_FIND_BY, default=FIND_CALLSIGN): _select(
            [FIND_CALLSIGN, FIND_REGISTRATION, FIND_ICAO24], "find_by"
        ),
        vol.Required(CONF_QUERY): TextSelector(),
        vol.Optional(CONF_NAME): TextSelector(),
        vol.Required(CONF_INTERVAL, default=DEFAULT_INTERVAL): INTERVAL,
    }
)


def _check_area(data: dict[str, Any]) -> dict[str, str]:
    """Fill in the radius and check it."""
    location = data[CONF_LOCATION] = {CONF_RADIUS: DEFAULT_RADIUS_M, **data[CONF_LOCATION]}
    if not MIN_RADIUS_M <= location[CONF_RADIUS] <= MAX_RADIUS_M:
        return {CONF_LOCATION: "radius"}
    return {}


def _check_flight(data: dict[str, Any], source: str) -> dict[str, str]:
    """Tidy the flight and check that the source can search for it."""
    find_by, query = data[CONF_FIND_BY], data[CONF_QUERY].strip().upper()
    if find_by == FIND_REGISTRATION:
        if source == OPENSKY:
            return {CONF_FIND_BY: "registration_not_supported"}
        data[CONF_QUERY] = query
        return {} if re.fullmatch(r"[A-Z0-9-]{2,10}", query) else {CONF_QUERY: "invalid_flight"}
    data[CONF_QUERY] = query = clean(query)
    if find_by == FIND_ICAO24:
        data[CONF_QUERY] = query.lower()
        return {} if re.fullmatch(r"[0-9A-F]{6}", query) else {CONF_QUERY: "invalid_icao24"}
    return {} if 2 <= len(query) <= 8 else {CONF_QUERY: "invalid_flight"}


def _check_times(data: dict[str, Any]) -> dict[str, str]:
    return {} if data[CONF_DAYS] else {CONF_DAYS: "no_days"}


class FlightSpotConfigFlow(ConfigFlow, domain=DOMAIN):
    """Choose the source, then the first area."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> FlightSpotOptionsFlow:
        """The settings page."""
        return FlightSpotOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, config_entry: ConfigEntry) -> dict[str, type[ConfigSubentryFlow]]:
        """What can be added."""
        return {SUBENTRY_AREA: AreaFlow, SUBENTRY_FLIGHT: FlightFlow}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose the source."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._data = dict(user_input)
            if self._data[CONF_SOURCE] == OPENSKY:
                return await self.async_step_opensky()
            if self._data[CONF_SOURCE] == ADSB_LOL:
                return await self.async_step_adsb_lol()
            if not (errors := await self._test()):
                return await self._source_done()
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(SOURCE_SCHEMA, self._current() | self._data),
            errors=errors,
        )

    async def async_step_adsb_lol(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Optional key."""
        return await self._credentials("adsb_lol", KEY_SCHEMA, user_input, {"site": "https://api.adsb.lol/docs"})

    async def async_step_opensky(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Optional API client."""
        links = {"account": "https://opensky-network.org", "terms": "https://opensky-network.org/about/terms-of-use"}
        return await self._credentials("opensky", OPENSKY_SCHEMA, user_input, links)

    async def _credentials(
        self, step: str, schema: vol.Schema, user_input: dict[str, Any] | None, links: dict[str, str]
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._data = {CONF_SOURCE: self._data[CONF_SOURCE], **{k: v.strip() for k, v in user_input.items() if v.strip()}}
            if (CONF_CLIENT_ID in self._data) != (CONF_CLIENT_SECRET in self._data):
                errors["base"] = "both_or_none"
            elif not (errors := await self._test()):
                return await self._source_done()
        return self.async_show_form(
            step_id=step,
            data_schema=self.add_suggested_values_to_schema(
                schema, {CONF_CLIENT_ID: self._data.get(CONF_CLIENT_ID)} if step == "opensky" else {}
            ),
            errors=errors,
            description_placeholders=links,
        )

    async def _test(self) -> dict[str, str]:
        client = create_client(async_get_clientsession(self.hass), self._data)
        try:
            await client.async_test(self.hass.config.latitude, self.hass.config.longitude)
        except AuthError:
            return {"base": "invalid_auth"}
        except RateLimitedError:
            return {"base": "rate_limited"}
        except FlightSpotError:
            return {"base": "cannot_connect"}
        return {}

    def _current(self) -> dict[str, Any]:
        return dict(self._get_reconfigure_entry().data) if self.source == SOURCE_RECONFIGURE else {}

    async def _source_done(self) -> ConfigFlowResult:
        if self.source in (SOURCE_REAUTH, SOURCE_RECONFIGURE):
            reauth = self.source == SOURCE_REAUTH
            entry = self._get_reauth_entry() if reauth else self._get_reconfigure_entry()
            # The update listener reloads the integration if something changed
            if not self.hass.config_entries.async_update_entry(entry, data=self._data):
                self.hass.config_entries.async_schedule_reload(entry.entry_id)
            return self.async_abort(reason="reauth_successful" if reauth else "reconfigure_successful")
        return await self.async_step_first_area()

    async def async_step_first_area(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The first area, 10 km around home if nothing is changed."""
        errors: dict[str, str] = {}
        if user_input is not None and not (errors := _check_area(user_input)):
            return self.async_create_entry(
                title="FlightSpot",
                data=self._data,
                options={CONF_FOLLOW: FOLLOW_ALWAYS, CONF_ROUTES: True},
                subentries=[
                    {
                        "subentry_type": SUBENTRY_AREA,
                        "title": user_input[CONF_NAME],
                        "data": {**user_input, CONF_FOLLOW: FOLLOW_DEFAULT},
                        "unique_id": None,
                    }
                ],
            )
        return self.async_show_form(
            step_id="first_area",
            data_schema=self.add_suggested_values_to_schema(AREA_SCHEMA, user_input or _home(self.hass)),
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change the source."""
        return await self.async_step_user()

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The key was rejected."""
        self._data = {CONF_SOURCE: entry_data[CONF_SOURCE]}
        if self._data[CONF_SOURCE] == OPENSKY:
            return await self.async_step_opensky()
        if self._data[CONF_SOURCE] == ADSB_LOL:
            return await self.async_step_adsb_lol()
        return await self.async_step_user()


def _home(hass: Any) -> dict[str, Any]:
    return {
        CONF_NAME: "FlightSpot",
        CONF_LOCATION: {
            CONF_LATITUDE: hass.config.latitude,
            CONF_LONGITUDE: hass.config.longitude,
            CONF_RADIUS: DEFAULT_RADIUS_M,
        },
    }


class FlightSpotOptionsFlow(OptionsFlow):
    """The settings page: when to follow, for every area and flight without a choice of its own."""

    def __init__(self) -> None:
        self._options: dict[str, Any] = {}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """When to follow, and routes."""
        if user_input is not None:
            self._options = {**self.config_entry.options, **user_input}
            if user_input[CONF_FOLLOW] == FOLLOW_TIMES:
                return await self.async_step_times()
            return self.async_create_entry(data=self._options)
        schema = vol.Schema(
            {
                vol.Required(CONF_FOLLOW, default=FOLLOW_ALWAYS): _select(FOLLOW_MODES, "follow_mode"),
                vol.Required(CONF_ROUTES, default=True): BooleanSelector(),
                vol.Required(CONF_MAX_MINUTES, default=DEFAULT_MAX_MINUTES): vol.All(
                    NumberSelector(
                        NumberSelectorConfig(
                            min=10, max=LONGEST_MINUTES, step=1, unit_of_measurement="min", mode=NumberSelectorMode.BOX
                        )
                    ),
                    vol.Coerce(int),
                ),
                vol.Required(CONF_ZOOM, default=DEFAULT_ZOOM): vol.All(
                    NumberSelector(
                        NumberSelectorConfig(min=MIN_ZOOM, max=MAX_ZOOM, step=1, mode=NumberSelectorMode.SLIDER)
                    ),
                    vol.Coerce(int),
                ),
            }
        )
        return self.async_show_form(
            step_id="init", data_schema=self.add_suggested_values_to_schema(schema, self.config_entry.options)
        )

    async def async_step_times(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Days and times."""
        errors: dict[str, str] = {}
        if user_input is not None and not (errors := _check_times(user_input)):
            return self.async_create_entry(data=self._options | user_input)
        return self.async_show_form(
            step_id="times",
            data_schema=self.add_suggested_values_to_schema(TIMES_SCHEMA, user_input or self._options),
            errors=errors,
        )


class _ItemFlow(ConfigSubentryFlow):
    """Add or change an area or a flight."""

    schema: vol.Schema

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    def _check(self, data: dict[str, Any]) -> dict[str, str]:
        raise NotImplementedError

    def _title(self) -> str:
        raise NotImplementedError

    def _defaults(self) -> dict[str, Any]:
        return {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """The form."""
        errors: dict[str, str] = {}
        existing = dict(self._get_reconfigure_subentry().data) if self.source == SOURCE_RECONFIGURE else {}
        if user_input is not None and not (errors := self._check(user_input)):
            self._data = user_input
            if user_input[CONF_FOLLOW] == FOLLOW_TIMES:
                return await self.async_step_times()
            return self._save()
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                self.schema.extend(FOLLOW_OWN), user_input or existing or self._defaults()
            ),
            errors=errors,
        )

    async_step_reconfigure = async_step_user

    async def async_step_times(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Its own days and times."""
        errors: dict[str, str] = {}
        existing = dict(self._get_reconfigure_subentry().data) if self.source == SOURCE_RECONFIGURE else {}
        if user_input is not None and not (errors := _check_times(user_input)):
            self._data |= user_input
            return self._save()
        return self.async_show_form(
            step_id="times",
            data_schema=self.add_suggested_values_to_schema(TIMES_SCHEMA, user_input or existing),
            errors=errors,
        )

    def _save(self) -> SubentryFlowResult:
        if self.source == SOURCE_RECONFIGURE:
            return self.async_update_and_abort(
                self._get_entry(), self._get_reconfigure_subentry(), title=self._title(), data=self._data
            )
        return self.async_create_entry(title=self._title(), data=self._data)


class AreaFlow(_ItemFlow):
    """An area."""

    schema = AREA_SCHEMA

    def _check(self, data: dict[str, Any]) -> dict[str, str]:
        return _check_area(data)

    def _title(self) -> str:
        return self._data[CONF_NAME]

    def _defaults(self) -> dict[str, Any]:
        return {CONF_LOCATION: _home(self.hass)[CONF_LOCATION]}


class FlightFlow(_ItemFlow):
    """A flight."""

    schema = FLIGHT_SCHEMA

    def _check(self, data: dict[str, Any]) -> dict[str, str]:
        return _check_flight(data, self._get_entry().data[CONF_SOURCE])

    def _title(self) -> str:
        return self._data.get(CONF_NAME) or self._data[CONF_QUERY].upper()
