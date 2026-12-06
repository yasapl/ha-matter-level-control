"""ControllerX-inspired remote mappings for Home Assistant."""

from __future__ import annotations

from weakref import WeakValueDictionary

from homeassistant.components import mqtt
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .const import (
    CONF_LIGHT,
    CONF_MAX_HOLD,
    CONF_OFF_OVERRIDE,
    CONF_RATE,
    CONF_TOPIC,
    DEFAULT_MAX_HOLD,
    DEFAULT_RATE,
    DOMAIN,
    MATTER_LEVEL,
)
from .controller import MatterLight, RodretController

type SuperControllerEntry = ConfigEntry[RodretController]


async def async_setup_entry(hass: HomeAssistant, entry: SuperControllerEntry) -> bool:
    """Set up the remote once MQTT and Matter Level Control are available."""
    if not await mqtt.async_wait_for_mqtt_client(hass):
        raise ConfigEntryNotReady("MQTT is unavailable")
    if not all(
        hass.services.has_service(MATTER_LEVEL, cmd) for cmd in ("move", "stop")
    ):
        raise ConfigEntryNotReady("Set up Matter Level Control in Devices & services")

    settings = {**entry.data, **entry.options}
    light_id = settings[CONF_LIGHT]
    targets: WeakValueDictionary[str, MatterLight] = hass.data.setdefault(
        DOMAIN, WeakValueDictionary()
    )
    target = targets.get(light_id)
    if target is None:
        target = targets[light_id] = MatterLight(hass, light_id)

    controller = RodretController(
        target,
        int(settings.get(CONF_RATE, DEFAULT_RATE)),
        int(settings.get(CONF_MAX_HOLD, DEFAULT_MAX_HOLD)),
        settings.get(CONF_OFF_OVERRIDE),
    )
    controller.unsubscribe = await mqtt.async_subscribe(
        hass, entry.data[CONF_TOPIC], controller.async_message
    )
    entry.runtime_data = controller
    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, controller.async_close)
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SuperControllerEntry) -> bool:
    """Unsubscribe the remote and stop its active hold."""
    await entry.runtime_data.async_close()
    return True
