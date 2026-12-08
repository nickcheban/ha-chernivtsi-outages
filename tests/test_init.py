"""Integration tests: setup, states, events, options."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.chernivtsi_outages.const import (
    CONF_GROUP,
    CONF_MAYBE_AS_OFF,
    DOMAIN,
)

from .conftest import RE_NEXT, RE_TODAY, load, make_page

TODAY_HTML = load("today_2026-12-08.html")
G8 = "1111111111110000m111111111000000m1110000m1111100"
G8_TOMORROW = "0000" + "1" * 20 + "0000m" + "1" * 19


def _mock(aioclient_mock: AiohttpClientMocker, today: str, nxt: str) -> None:
    aioclient_mock.clear_requests()
    aioclient_mock.get(RE_NEXT, text=nxt)
    aioclient_mock.get(RE_TODAY, text=today)


async def _setup(hass: HomeAssistant, options: dict | None = None) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Група 8",
        unique_id="group_8",
        data={CONF_GROUP: 8},
        options=options or {},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.fixture
async def kyiv_time(hass: HomeAssistant, freezer: FrozenDateTimeFactory):
    # 15:52 Kyiv = 13:52 UTC on 08.12.2026 (slot 31: 15:30-16:00 is "off").
    await hass.config.async_set_time_zone("Europe/Kyiv")
    freezer.move_to("2026-12-08 13:52:00+00:00")
    return freezer


async def test_setup_and_states(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, kyiv_time
) -> None:
    # ?next without tomorrow returns today's page again (observed on the site).
    _mock(aioclient_mock, TODAY_HTML, TODAY_HTML)
    entry = await _setup(hass)
    assert entry.state is ConfigEntryState.LOADED

    assert hass.states.get("sensor.vidkliuchennia_grupa_8_current_state").state == "off"
    assert (
        hass.states.get("binary_sensor.vidkliuchennia_grupa_8_power_by_schedule").state
        == "off"
    )
    today = hass.states.get("sensor.vidkliuchennia_grupa_8_schedule_today")
    assert today.state == G8
    assert today.attributes["as_of"] == "15:30"
    assert today.attributes["date"] == "2026-12-08"
    assert (
        hass.states.get("sensor.vidkliuchennia_grupa_8_schedule_tomorrow").state
        == "unknown"
    )

    # Now in 15:30-16:00 off; maybe 16:00-16:30 counts as off by default.
    end = hass.states.get("sensor.vidkliuchennia_grupa_8_outage_end").state
    assert end == "2026-12-08T14:30:00+00:00"  # 16:30 Kyiv
    nxt = hass.states.get("sensor.vidkliuchennia_grupa_8_next_outage").state
    assert nxt == "2026-12-08T16:00:00+00:00"  # 18:00 Kyiv
    # 6 off + 1 maybe in the morning? No: 4 off + 1 m, 6 off + 1 m, 4 off + 1 m, 2 off = 19 slots
    assert (
        float(
            hass.states.get("sensor.vidkliuchennia_grupa_8_without_power_today").state
        )
        == 9.5
    )


async def test_slot_boundary_flips_state(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, kyiv_time
) -> None:
    _mock(aioclient_mock, TODAY_HTML, TODAY_HTML)
    await _setup(hass)
    eid = "binary_sensor.vidkliuchennia_grupa_8_power_by_schedule"
    assert hass.states.get(eid).state == "off"
    # 16:30:01 Kyiv -> slot 33 is "on"; no refetch needed.
    kyiv_time.move_to("2026-12-08 14:30:01+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(eid).state == "on"


async def test_maybe_option(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, kyiv_time
) -> None:
    _mock(aioclient_mock, TODAY_HTML, TODAY_HTML)
    kyiv_time.move_to("2026-12-08 14:10:00+00:00")  # 16:10 Kyiv, slot 32 = maybe
    await _setup(hass, {CONF_MAYBE_AS_OFF: False})
    assert (
        hass.states.get("sensor.vidkliuchennia_grupa_8_current_state").state == "maybe"
    )
    assert (
        hass.states.get("binary_sensor.vidkliuchennia_grupa_8_power_by_schedule").state
        == "on"
    )


async def test_tomorrow_published_and_changed_events(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, kyiv_time
) -> None:
    _mock(aioclient_mock, TODAY_HTML, TODAY_HTML)
    await _setup(hass)
    ev = "event.vidkliuchennia_grupa_8_schedule_update"
    assert hass.states.get(ev).state == "unknown"

    # Evening: tomorrow appears on ?next.
    _mock(
        aioclient_mock, TODAY_HTML, make_page("09.12.2026", "21:30", {8: G8_TOMORROW})
    )
    kyiv_time.tick(timedelta(minutes=6))
    async_fire_time_changed(hass, fire_all=True)
    await hass.async_block_till_done(wait_background_tasks=True)

    state = hass.states.get(ev)
    assert state.attributes["event_type"] == "tomorrow_published"
    assert state.attributes["date"] == "2026-12-09"
    assert state.attributes["current"] == G8_TOMORROW
    tomorrow = hass.states.get("sensor.vidkliuchennia_grupa_8_schedule_tomorrow")
    assert tomorrow.state == G8_TOMORROW
    assert (
        float(
            hass.states.get(
                "sensor.vidkliuchennia_grupa_8_without_power_tomorrow"
            ).state
        )
        == 4.5
    )

    # Today's schedule changes (version 16:00).
    changed = "1" * 48
    _mock(
        aioclient_mock,
        make_page("08.12.2026", "16:00", {8: changed}),
        make_page("09.12.2026", "21:30", {8: G8_TOMORROW}),
    )
    kyiv_time.tick(timedelta(minutes=6))
    async_fire_time_changed(hass, fire_all=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    state = hass.states.get(ev)
    assert state.attributes["event_type"] == "schedule_changed"
    assert state.attributes["previous"] == G8
    assert state.attributes["current"] == changed
    assert state.attributes["as_of"] == "16:00"


async def test_after_midnight_uses_next_page(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, kyiv_time
) -> None:
    """Main page still shows yesterday shortly after midnight."""
    _mock(
        aioclient_mock, TODAY_HTML, make_page("09.12.2026", "21:30", {8: G8_TOMORROW})
    )
    kyiv_time.move_to("2026-12-08 22:10:00+00:00")  # 00:10 Kyiv on 09.12
    await _setup(hass)
    assert (
        hass.states.get("sensor.vidkliuchennia_grupa_8_schedule_today").state
        == G8_TOMORROW
    )
    assert hass.states.get("sensor.vidkliuchennia_grupa_8_current_state").state == "off"


async def test_site_down_keeps_cache(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, kyiv_time
) -> None:
    _mock(aioclient_mock, TODAY_HTML, TODAY_HTML)
    await _setup(hass)
    aioclient_mock.clear_requests()
    aioclient_mock.get(RE_NEXT, status=502)
    aioclient_mock.get(RE_TODAY, status=502)
    kyiv_time.tick(timedelta(minutes=6))
    async_fire_time_changed(hass, fire_all=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    # Poll failed: entities keep working on the cached schedule (15:58 -> off).
    assert hass.states.get("sensor.vidkliuchennia_grupa_8_current_state").state == "off"
    diag = hass.states.get("sensor.vidkliuchennia_grupa_8_last_schedule_change")
    assert diag.attributes["last_update_success"] is False
    _mock(aioclient_mock, TODAY_HTML, TODAY_HTML)
    kyiv_time.tick(timedelta(minutes=6))
    async_fire_time_changed(hass, fire_all=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    # 16:04 -> slot 32 is "maybe".
    assert (
        hass.states.get("sensor.vidkliuchennia_grupa_8_current_state").state == "maybe"
    )


async def test_calendar_events(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, kyiv_time
) -> None:
    _mock(aioclient_mock, TODAY_HTML, TODAY_HTML)
    await _setup(hass)
    resp = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": "calendar.vidkliuchennia_grupa_8_outages",
            "start_date_time": "2026-12-08T00:00:00+02:00",
            "end_date_time": "2026-12-09T00:00:00+02:00",
        },
        blocking=True,
        return_response=True,
    )
    events = resp["calendar.vidkliuchennia_grupa_8_outages"]["events"]
    assert [(e["start"][11:16], e["end"][11:16], e["summary"]) for e in events] == [
        ("06:00", "08:00", "Відключення"),
        ("08:00", "08:30", "Можливо заживлені"),
        ("13:00", "16:00", "Відключення"),
        ("16:00", "16:30", "Можливо заживлені"),
        ("18:00", "20:00", "Відключення"),
        ("20:00", "20:30", "Можливо заживлені"),
        ("23:00", "00:00", "Відключення"),
    ]
