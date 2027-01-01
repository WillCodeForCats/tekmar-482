"""The Tekmar 482 Gateway Integration."""

import asyncio
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntry
from homeassistant.helpers.storage import Store

from . import hub
from .const import (
    CONF_SETBACK_ENABLE,
    DEVICE_FEATURES,
    DOMAIN,
    STORAGE_KEY,
    STORAGE_VERSION_MAJOR,
)

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[str] = [
    Platform.SENSOR,
    Platform.CLIMATE,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
]

type TekmarConfigEntry = ConfigEntry[hub.TekmarHub]


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate an old config entry."""
    if entry.version > 1:
        # Downgraded from a future version we cannot read.
        return False

    return True


def _strip_model(entry_id: str, unique_id: str, models: set[str]) -> str | None:
    """Return a device unique id without its model, or None if it has none.

    Old device entity unique ids are "{entry}-{model}-{address}-{suffix}".
    """
    prefix = f"{entry_id}-"
    if not unique_id.startswith(prefix):
        return None

    parts = unique_id[len(prefix) :].split("-", 2)
    if len(parts) != 3:
        return None

    model, address, suffix = parts
    if model not in models or not address.isdigit():
        return None

    return f"{prefix}{address}-{suffix}"


def _is_current_model(dev_reg: dr.DeviceRegistry, entity: er.RegistryEntry) -> bool:
    """Return True if the entity's unique id has its device's current model."""
    if entity.device_id is None:
        return False
    device = dev_reg.async_get(entity.device_id)
    if device is None or device.model is None:
        return False
    prefix = f"{entity.config_entry_id}-"
    return entity.unique_id.startswith(f"{prefix}{device.model}-")


async def async_setup_entry(hass: HomeAssistant, entry: TekmarConfigEntry) -> bool:
    """Set up a Tekmar Gateway from config entry."""
    tekmar_gateway = hub.TekmarHub(
        hass,
        entry.entry_id,
        entry.data[CONF_NAME],
        entry.data[CONF_HOST],
        entry.data[CONF_PORT],
        entry.options.get(CONF_SETBACK_ENABLE),
    )

    try:
        await tekmar_gateway.async_init_tha()
    except (Exception, asyncio.CancelledError):
        await tekmar_gateway.async_abort_setup()
        raise

    entry.runtime_data = tekmar_gateway

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Tracked by the hub so shutdown() can cancel them on unload.
    tekmar_gateway.add_task(
        entry.async_create_background_task(
            hass, tekmar_gateway.run(), f"{DOMAIN}_{entry.entry_id}_run"
        )
    )
    tekmar_gateway.add_task(
        entry.async_create_background_task(
            hass, tekmar_gateway.timekeeper(), f"{DOMAIN}_{entry.entry_id}_timekeeper"
        )
    )

    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    return True


async def async_unload_entry(hass: HomeAssistant, entry: TekmarConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        await entry.runtime_data.shutdown()

    return unload_ok


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Handle an options update."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_remove_config_entry_device(
    hass: HomeAssistant, config_entry: ConfigEntry, device_entry: DeviceEntry
) -> bool:
    """Allow the user to delete a device from the UI."""

    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Handle removal of an entry."""

    store: Store[dict[str, Any]] = Store(
        hass,
        STORAGE_VERSION_MAJOR,
        STORAGE_KEY,
    )

    async with hub.storage_lock(hass):
        data = await store.async_load()
        if data is not None and entry.entry_id in data:
            del data[entry.entry_id]
            await store.async_save(data)
