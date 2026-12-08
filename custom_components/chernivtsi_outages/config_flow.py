"""Config and options flow."""

from __future__ import annotations

from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_GROUP,
    CONF_MAYBE_AS_OFF,
    CONF_SCAN_INTERVAL,
    DEFAULT_MAYBE_AS_OFF,
    DEFAULT_SCAN_MINUTES,
    DOMAIN,
    GROUPS,
    MAX_SCAN_MINUTES,
    MIN_SCAN_MINUTES,
    REQUEST_TIMEOUT,
    URL_TODAY,
)
from .parser import ScheduleParseError, parse_page

_GROUP_SELECTOR = SelectSelector(
    SelectSelectorConfig(
        options=[str(g) for g in GROUPS],
        mode=SelectSelectorMode.DROPDOWN,
        translation_key="group",
    )
)


class ChernivtsiOutagesConfigFlow(ConfigFlow, domain=DOMAIN):
    """Pick the outage group."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            group = int(user_input[CONF_GROUP])
            await self.async_set_unique_id(f"group_{group}")
            self._abort_if_unique_id_configured()
            try:
                session = async_get_clientsession(self.hass)
                async with session.get(
                    URL_TODAY, timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
                ) as resp:
                    resp.raise_for_status()
                    parse_page(await resp.text())
            except (aiohttp.ClientError, TimeoutError):
                errors["base"] = "cannot_connect"
            except ScheduleParseError:
                errors["base"] = "invalid_page"
            else:
                return self.async_create_entry(
                    title=f"Група {group}", data={CONF_GROUP: group}
                )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_GROUP): _GROUP_SELECTOR}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return ChernivtsiOutagesOptionsFlow()


class ChernivtsiOutagesOptionsFlow(OptionsFlowWithReload):
    """Polling interval and how to treat "maybe" slots."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            user_input[CONF_SCAN_INTERVAL] = int(user_input[CONF_SCAN_INTERVAL])
            return self.async_create_entry(data=user_input)

        opts = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_MINUTES),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=MIN_SCAN_MINUTES,
                        max=MAX_SCAN_MINUTES,
                        step=1,
                        mode=NumberSelectorMode.BOX,
                        unit_of_measurement="min",
                    )
                ),
                vol.Required(
                    CONF_MAYBE_AS_OFF,
                    default=opts.get(CONF_MAYBE_AS_OFF, DEFAULT_MAYBE_AS_OFF),
                ): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
