"""Tests for the explicit, least-privilege charging-control opt-in."""
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.clever.api import CleverApiClient
from custom_components.clever.const import CONF_CHARGING_CONTROL
from custom_components.clever.exceptions import CleverApiError
from tests.conftest import entity_id, transactions


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "method,path",
    [
        ("POST", "/smartcharging/chargePoints/box/connectors/1/boost"),
        ("PUT", "/chargingprofiles/profile/departure-time"),
        ("PUT", "/chargingprofiles/profile/power-required"),
        ("DELETE", "/installations"),
        ("GET", "/unknown"),
    ],
)
async def test_opt_in_still_blocks_unapproved_requests(method, path):
    session = MagicMock()
    client = CleverApiClient(session, allow_charging_control=True)
    client.async_ensure_token = AsyncMock()

    with pytest.raises(CleverApiError, match="permissions"):
        await client._async_request(method, path)

    client.async_ensure_token.assert_not_awaited()
    session.request.assert_not_called()


@pytest.mark.asyncio
async def test_default_read_only_blocks_approved_control_routes():
    session = MagicMock()
    client = CleverApiClient(session)
    client.async_ensure_token = AsyncMock()

    with pytest.raises(CleverApiError, match="permissions"):
        await client.async_timebox_boost("box", 1, 60)
    with pytest.raises(CleverApiError, match="permissions"):
        await client.async_unboost("box", 1)

    client.async_ensure_token.assert_not_awaited()
    session.request.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("duration", [60, 180])
async def test_opt_in_allows_only_the_two_timed_durations(duration):
    client = CleverApiClient(MagicMock(), allow_charging_control=True)
    client._async_request = AsyncMock(return_value={"ok": True})

    await client.async_timebox_boost("box-1", 1, duration)

    client._async_request.assert_awaited_once_with(
        "POST",
        f"/smartcharging/chargePoints/box-1/connectors/1/timebox-boost",
        params={"durationInMinutes": duration},
    )


@pytest.mark.asyncio
async def test_opt_in_allows_reenable_command():
    client = CleverApiClient(MagicMock(), allow_charging_control=True)
    client._async_request = AsyncMock(return_value=None)

    await client.async_unboost("box-1", 1)

    client._async_request.assert_awaited_once_with(
        "POST", "/smartcharging/chargePoints/box-1/connectors/1/unboost"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("duration", [0, 1, 120, 240, 181])
async def test_opt_in_rejects_all_other_timed_durations(duration):
    client = CleverApiClient(MagicMock(), allow_charging_control=True)
    client._async_request = AsyncMock()

    with pytest.raises(CleverApiError, match="Only 60-minute and 180-minute"):
        await client.async_timebox_boost("box-1", 1, duration)

    client._async_request.assert_not_awaited()


@pytest.mark.asyncio
async def test_control_select_is_absent_by_default(hass, setup_integration):
    entry = await setup_integration()
    assert entity_id(hass, "select", f"{entry.entry_id}_smart_charging") is None


@pytest.mark.asyncio
async def test_control_select_requires_explicit_opt_in(hass, setup_integration):
    entry = await setup_integration({CONF_CHARGING_CONTROL: True})
    assert entity_id(hass, "select", "CB1_1_smart_charging") is not None


@pytest.mark.asyncio
async def test_live_session_exposes_home_location_and_freshness(
    hass, api, setup_integration, refresh_live
):
    entry = await setup_integration()
    home = entity_id(hass, "binary_sensor", "clever_live_status_home_session")
    updated = entity_id(hass, "sensor", "clever_live_status_live_data_updated_at")

    assert hass.states.get(home).state == "on"
    assert hass.states.get(updated).state != "unknown"

    api["state"]["live"] = transactions(charge_point="PUBLIC-CP")
    await refresh_live(entry)
    assert hass.states.get(home).state == "off"
