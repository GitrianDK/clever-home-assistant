"""Sensor platform for Clever."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import ExtraStoredData
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import CleverDataUpdateCoordinator
from .energy_total import EnergyTotal
from .entity import CleverChargerEntity, CleverLiveStatusEntity, find_charger_device_info
from .live_status_coordinator import CleverLiveStatusCoordinator
from .models import CleverCharger

SENSOR_DESCRIPTIONS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(key="status", translation_key="status"),
    SensorEntityDescription(
        key="last_seen",
        translation_key="last_seen",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(key="model", translation_key="model"),
    SensorEntityDescription(key="phase_count", translation_key="phase_count"),
    SensorEntityDescription(
        key="ampere", translation_key="ampere", native_unit_of_measurement="A"
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up Clever sensors."""
    coordinator: CleverDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        CleverSensor(coordinator, charger_id, description)
        for charger_id in coordinator.data
        for description in SENSOR_DESCRIPTIONS
    )

    live_status_coordinator: CleverLiveStatusCoordinator | None = hass.data[DOMAIN].get(
        f"{entry.entry_id}_live"
    )
    if live_status_coordinator is not None:
        async_add_entities(
            CleverLiveStatusSensor(live_status_coordinator, coordinator, description)
            for description in LIVE_STATUS_SENSOR_DESCRIPTIONS
        )
        async_add_entities(
            [
                CleverEnergyTotalSensor(live_status_coordinator, coordinator),
                CleverEnergyTotalSensor(live_status_coordinator, coordinator, away=True),
            ]
        )


class CleverSensor(CleverChargerEntity, SensorEntity):
    """A single read-only piece of information about a charger."""

    def __init__(
        self,
        coordinator: CleverDataUpdateCoordinator,
        charger_unique_id: str,
        description: SensorEntityDescription,
    ) -> None:
        super().__init__(coordinator, charger_unique_id)
        self.entity_description = description
        self._attr_unique_id = f"{charger_unique_id}_{description.key}"

    @property
    def device_info(self) -> DeviceInfo | None:
        # A timestamp that changes with every charger poll adds noise to the
        # charger's device activity. Keep it available as an entity, but do not
        # associate it with the charger device.
        if self.entity_description.key == "last_seen":
            return None
        return super().device_info

    @property
    def native_value(self) -> str | int | datetime | None:
        charger: CleverCharger = self._charger
        key = self.entity_description.key
        if key == "status":
            return charger.detailed_installation_status or charger.installation_status
        if key == "last_seen":
            return dt_util.parse_datetime(charger.last_seen) if charger.last_seen else None
        if key == "model":
            return charger.model_name
        if key == "phase_count":
            return charger.phase_count
        if key == "ampere":
            return charger.ampere
        return None


LIVE_STATUS_SENSOR_DESCRIPTIONS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="live_data_updated_at",
        translation_key="live_data_updated_at",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(key="live_charging_status", translation_key="live_charging_status"),
    SensorEntityDescription(
        key="live_energy_delivered",
        translation_key="live_energy_delivered",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement="kWh",
    ),
    SensorEntityDescription(
        key="live_estimated_finish_time",
        translation_key="live_estimated_finish_time",
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
    SensorEntityDescription(
        key="live_session_started_at",
        translation_key="live_session_started_at",
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
    SensorEntityDescription(key="live_status_message", translation_key="live_status_message"),
)


class CleverLiveStatusSensor(CleverLiveStatusEntity, SensorEntity):
    """A read-only piece of live charging-session data (read from Firestore)."""

    def __init__(
        self,
        coordinator: CleverLiveStatusCoordinator,
        main_coordinator: CleverDataUpdateCoordinator,
        description: SensorEntityDescription,
    ) -> None:
        super().__init__(coordinator, main_coordinator)
        self.entity_description = description
        self._attr_unique_id = f"clever_live_status_{description.key}"

    @property
    def device_info(self) -> DeviceInfo | None:
        # The freshness timestamp changes on each 10-second poll. Keep it
        # available for automations without adding those poll updates to the
        # home charger's device activity.
        if self.entity_description.key == "live_data_updated_at":
            return None
        return super().device_info

    @property
    def native_value(self) -> str | float | datetime | None:
        status = self.coordinator.data
        if status is None:
            return None
        if self.entity_description.key == "live_data_updated_at":
            return status.captured_at
        if self.entity_description.key == "live_charging_status":
            return status.cpms_charging_status
        if self.entity_description.key == "live_energy_delivered":
            return status.total_kwh_delivered
        if self.entity_description.key == "live_estimated_finish_time":
            return status.estimated_finish_time
        if self.entity_description.key == "live_session_started_at":
            return status.session_started_at
        if self.entity_description.key == "live_status_message":
            return status.status_message
        return None

    @property
    def extra_state_attributes(self) -> dict[str, str | None] | None:
        if self.entity_description.key != "live_status_message":
            return None
        status = self.coordinator.data
        if status is None:
            return None
        return {"subtitle": status.status_subtitle, "segment_state": status.segment_state}


@dataclass
class _EnergyTotalStoredData(ExtraStoredData):
    total: EnergyTotal

    def as_dict(self) -> dict[str, Any]:
        return self.total.as_dict()


class CleverEnergyTotalSensor(CleverLiveStatusEntity, RestoreSensor):
    """Total energy delivered by the charger, across all sessions.

    Clever only reports the energy of the current session, so this adds up the
    sessions and keeps the total across restarts. Usable in the energy dashboard.

    The live sessions are per account, so they include charging away from home
    (public chargers, with the same Clever app). The home sensor only counts
    sessions on one of the account's own chargers, the away sensor the rest.
    """

    _attr_translation_key = "energy_total"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = "kWh"
    _attr_suggested_display_precision = 2

    def __init__(
        self,
        coordinator: CleverLiveStatusCoordinator,
        main_coordinator: CleverDataUpdateCoordinator,
        away: bool = False,
    ) -> None:
        super().__init__(coordinator, main_coordinator)
        self._away = away
        self._attr_translation_key = "energy_away" if away else "energy_total"
        self._attr_unique_id = "clever_energy_away" if away else "clever_energy_total"
        self._total = EnergyTotal()
        self._restored = False

    @property
    def available(self) -> bool:
        # the total is still valid between sessions, when there is no live data
        return self.coordinator.last_update_success

    @property
    def device_info(self) -> DeviceInfo | None:
        # stay on the home charger's device, also while an away session is current
        for charger in self._main_coordinator.data.values():
            return find_charger_device_info(self._main_coordinator, charger.charge_box_id)
        return None

    @callback
    def _async_link_to_charger_device(self) -> None:
        """Keep the device from device_info (the base class follows the live session)."""

    @property
    def native_value(self) -> float:
        return round(self._total.total_kwh, 3)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        # the live "energy delivered" follows whatever session is newest, home or away
        return {"last_session_kwh": round(self._total.session_kwh, 3)}

    def _location(self, charge_point_id: str | None) -> bool | None:
        """Return home/away, or None when Clever did not identify the charge point."""
        if not charge_point_id:
            return None
        known = {charger.charge_box_id for charger in self._main_coordinator.data.values()}
        return charge_point_id in known

    @property
    def extra_restore_state_data(self) -> _EnergyTotalStoredData:
        return _EnergyTotalStoredData(self._total)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (stored := await self.async_get_last_extra_data()) is not None:
            self._total = EnergyTotal.from_dict(stored.as_dict())
            self._restored = True
        self._update_total()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_total()
        super()._handle_coordinator_update()

    @callback
    def _update_total(self) -> None:
        status = self.coordinator.data
        if status is None:
            return
        if not self._main_coordinator.last_update_success or not self._main_coordinator.data:
            # without the list of our own chargers a home session would look like
            # one away from home and be counted twice, so wait for the list
            return
        records = status.session_energy_records or []
        if not records and status.session_id and status.total_kwh_delivered is not None:
            from .live_status import SessionEnergy
            records = [SessionEnergy(status.session_id, status.charge_point_id, status.total_kwh_delivered)]

        if not self._restored:
            # On first setup, count all sessions still retained by Firestore once.
            # Restored ledgers already have high-water marks and reconcile new growth.
            for record in records:
                location = self._location(record.charge_point_id)
                if location is not None and (location != self._away):
                    self._total.update(record.session_id, record.total_kwh)
            self._restored = True
            return

        for record in records:
            location = self._location(record.charge_point_id)
            # Unknown charge points are held out of both totals until their identity
            # can be established; missing IDs are never assumed to be home or away.
            if location is not None and (location != self._away):
                self._total.update(record.session_id, record.total_kwh)
