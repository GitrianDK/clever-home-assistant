"""The Clever integration."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import CleverApiClient
from .const import CONF_CHARGING_CONTROL, CONF_REFRESH_TOKEN, DOMAIN
from .coordinator import CleverDataUpdateCoordinator
from .live_status_coordinator import CleverLiveStatusCoordinator

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.SENSOR,
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Clever from a config entry."""
    session = async_get_clientsession(hass)
    charging_control_enabled = entry.options.get(CONF_CHARGING_CONTROL, False)
    client = CleverApiClient(
        session,
        refresh_token=entry.data[CONF_REFRESH_TOKEN],
        allow_charging_control=charging_control_enabled,
    )

    coordinator = CleverDataUpdateCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    # Live charging status comes straight from Firestore using the same login, so it's
    # always available. A transient failure here must not block setup, so refresh softly
    # and let live entities report unavailable until data arrives.
    live_status_coordinator = CleverLiveStatusCoordinator(hass, client)
    await live_status_coordinator.async_refresh()
    hass.data[DOMAIN][f"{entry.entry_id}_live"] = live_status_coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
        hass.data[DOMAIN].pop(f"{entry.entry_id}_live", None)
    return unload_ok
