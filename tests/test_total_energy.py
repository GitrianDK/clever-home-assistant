"""Total energy sensor (issue #5)."""
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.helpers import entity_registry as er

from .conftest import entity_id, transactions


async def test_total_energy_adds_up_sessions(hass, api, setup_integration, refresh_live):
    api["state"]["live"] = transactions(session="old", wh=41190)
    entry = await setup_integration()
    total = entity_id(hass, "sensor", "clever_energy_total")
    state = hass.states.get(total)
    # a completed session still retained by Firestore is included on first setup
    assert float(state.state) == pytest.approx(41.19)
    assert state.attributes["state_class"] == "total_increasing"
    assert state.attributes["unit_of_measurement"] == "kWh"

    for session, wh in (("s1", 1500), ("s1", 4000), ("s2", 500), ("s2", 2250)):
        api["state"]["live"] = transactions(session=session, wh=wh)
        await refresh_live(entry)
    assert float(hass.states.get(total).state) == pytest.approx(47.44)

    # between sessions there is no live data, but the total stays available
    api["state"]["live"] = {}
    await refresh_live(entry)
    assert float(hass.states.get(total).state) == pytest.approx(47.44)


async def test_charging_away_is_kept_apart(hass, api, setup_integration, refresh_live):
    """Sessions on public chargers are kept apart and duplicate snapshots are ignored."""
    entry = await setup_integration()
    home = entity_id(hass, "sensor", "clever_energy_total")
    away = entity_id(hass, "sensor", "clever_energy_away")

    api["state"]["live"] = transactions(session="home", wh=2000)
    await refresh_live(entry)
    api["state"]["live"] = transactions(session="public", wh=1000, charge_point="PUBLIC-1")
    await refresh_live(entry)
    await refresh_live(entry)
    api["state"]["live"] = transactions(session="public", wh=3775, charge_point="PUBLIC-1")
    await refresh_live(entry)

    assert float(hass.states.get(home).state) == pytest.approx(2.0)
    assert float(hass.states.get(away).state) == pytest.approx(3.775)
    reg = er.async_get(hass)
    assert reg.async_get(home).device_id == reg.async_get(away).device_id is not None


async def test_multiple_sessions_visible_after_downtime_are_reconciled(
    hass, api, setup_integration, refresh_live
):
    """Every session returned by Firestore contributes once, including after downtime."""
    entry = await setup_integration()
    home = entity_id(hass, "sensor", "clever_energy_total")
    first = transactions(session="finished-1", wh=4000)["documents"][0]
    second = transactions(session="finished-2", wh=2500)["documents"][0]
    api["state"]["live"] = {"documents": [first, second]}
    await refresh_live(entry)
    assert float(hass.states.get(home).state) == pytest.approx(6.5)
    await refresh_live(entry)
    assert float(hass.states.get(home).state) == pytest.approx(6.5)


async def test_unknown_charge_point_is_not_counted(hass, api, setup_integration, refresh_live):
    entry = await setup_integration()
    home = entity_id(hass, "sensor", "clever_energy_total")
    away = entity_id(hass, "sensor", "clever_energy_away")
    document = transactions(session="unknown", wh=5000)["documents"][0]
    del document["fields"]["chargePointId"]
    api["state"]["live"] = {"documents": [document]}
    await refresh_live(entry)
    assert float(hass.states.get(home).state) == 0
    assert float(hass.states.get(away).state) == 0


@pytest.mark.parametrize("outage", ["empty", "error"])
async def test_home_session_is_not_counted_away_while_chargers_are_missing(
    hass, api, setup_integration, refresh_live, outage
):
    """A brief Clever outage must not move a finished home session to the away total."""
    from custom_components.clever.api import CleverApiError
    from custom_components.clever.const import DOMAIN

    entry = await setup_integration()
    home = entity_id(hass, "sensor", "clever_energy_total")
    away = entity_id(hass, "sensor", "clever_energy_away")
    main = hass.data[DOMAIN][entry.entry_id]

    api["state"]["live"] = transactions(session="h1", wh=59705)
    await refresh_live(entry)
    assert float(hass.states.get(home).state) == pytest.approx(59.705)

    # the list of chargers comes back empty, or fails, while the live data still shows h1
    with patch(
        "custom_components.clever.api.CleverApiClient.async_get_installations",
        AsyncMock(return_value=[]) if outage == "empty"
        else AsyncMock(side_effect=CleverApiError("down")),
    ):
        await main.async_refresh()
        await hass.async_block_till_done()
        await refresh_live(entry)
    assert float(hass.states.get(away).state) == 0

    # once the chargers are back nothing is counted twice, and new energy still counts
    await main.async_refresh()
    await refresh_live(entry)
    api["state"]["live"] = transactions(session="h2", wh=1000)
    await refresh_live(entry)
    assert float(hass.states.get(away).state) == 0
    assert float(hass.states.get(home).state) == pytest.approx(60.705)
