"""Config / options flow tests."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.chernivtsi_outages.const import (
    CONF_GROUP,
    CONF_MAYBE_AS_OFF,
    CONF_SCAN_INTERVAL,
    DOMAIN,
)

from .conftest import RE_NEXT, RE_TODAY, load


async def test_user_flow(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(RE_NEXT, text=load("today_2026-12-08.html"))
    aioclient_mock.get(RE_TODAY, text=load("today_2026-12-08.html"))
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_GROUP: "8"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_GROUP: 8}
    assert result["title"] == "Група 8"
    await hass.async_block_till_done()

    # Same group again -> abort.
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_GROUP: "8"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_user_flow_errors(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(RE_TODAY, text="<html>maintenance</html>")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_GROUP: "3"}
    )
    assert result["errors"] == {"base": "invalid_page"}

    aioclient_mock.clear_requests()
    aioclient_mock.get(RE_TODAY, status=503)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_GROUP: "3"}
    )
    assert result["errors"] == {"base": "cannot_connect"}


async def test_options_flow(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(RE_NEXT, text=load("today_2026-12-08.html"))
    aioclient_mock.get(RE_TODAY, text=load("today_2026-12-08.html"))
    entry = MockConfigEntry(domain=DOMAIN, unique_id="group_8", data={CONF_GROUP: 8})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 10, CONF_MAYBE_AS_OFF: False}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options == {CONF_SCAN_INTERVAL: 10, CONF_MAYBE_AS_OFF: False}
    assert entry.runtime_data.update_interval.total_seconds() == 600
