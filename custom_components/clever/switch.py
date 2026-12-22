"""Switch platform for local Clever smart-charging automation control."""
from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_CHARGING_CONTROL, DOMAIN
from .coordinator import CleverDataUpdateCoordinator
from .entity import CleverChargerEntity

_AUTOMATION_ENABLED_HELPER = "input_boolean.clever_automatic_charging_enabled"


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the local automation switch when its package helper exists."""
    if not entry.options.get(CONF_CHARGING_CONTROL, False):
        return

    coordinator: CleverDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    if not coordinator.data or hass.states.get(_AUTOMATION_ENABLED_HELPER) is None:
        return

    # This is an integration-level toggle represented by one entity on one charger.
    # It only controls the Home Assistant package helper; it never calls Clever.
    charger_id = sorted(coordinator.data)[0]
    async_add_entities([CleverAutomaticChargingSwitch(coordinator, charger_id)])


class CleverAutomaticChargingSwitch(CleverChargerEntity, SwitchEntity):
    """Enable or disable the package automation without issuing a Clever command."""

    _attr_translation_key = "automatic_charging"
    _attr_icon = "mdi:ev-station"

    def __init__(
        self, coordinator: CleverDataUpdateCoordinator, charger_unique_id: str
    ) -> None:
        super().__init__(coordinator, charger_unique_id)
        self._attr_unique_id = f"{charger_unique_id}_automatic_charging"

    @property
    def is_on(self) -> bool:
        """Return whether the Home Assistant automation helper is enabled."""
        state = self.hass.states.get(_AUTOMATION_ENABLED_HELPER)
        return state is not None and state.state == "on"

    @property
    def available(self) -> bool:
        """Require both the charger and package helper to be available."""
        return (
            super().available
            and self.hass.states.get(_AUTOMATION_ENABLED_HELPER) is not None
        )

    async def async_added_to_hass(self) -> None:
        """Track changes to the helper, including changes made outside this switch."""
        await super().async_added_to_hass()

        @callback
        def helper_changed(_: Event) -> None:
            self.async_write_ha_state()

        self.async_on_remove(
            async_track_state_change_event(
                self.hass, [_AUTOMATION_ENABLED_HELPER], helper_changed
            )
        )

    async def async_turn_on(self, **kwargs: object) -> None:
        """Enable the Home Assistant package automation."""
        await self.hass.services.async_call(
            "input_boolean",
            "turn_on",
            {"entity_id": _AUTOMATION_ENABLED_HELPER},
            blocking=True,
        )

    async def async_turn_off(self, **kwargs: object) -> None:
        """Disable the Home Assistant package automation."""
        await self.hass.services.async_call(
            "input_boolean",
            "turn_off",
            {"entity_id": _AUTOMATION_ENABLED_HELPER},
            blocking=True,
        )
