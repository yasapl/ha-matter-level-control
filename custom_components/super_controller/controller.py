"""Translate RODRET MQTT actions and coordinate Matter dimming."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components import mqtt
from homeassistant.const import ATTR_ENTITY_ID, SERVICE_TURN_OFF, SERVICE_TURN_ON
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

from .const import MATTER_LEVEL

_LOGGER = logging.getLogger(__name__)

DIRECTIONS = {"brightness_move_up": "up", "brightness_move_down": "down"}
RODRET_ACTIONS = {*DIRECTIONS, "on", "off", "brightness_stop"}


@dataclass
class Movement:
    """A native movement and the timeout belonging to it."""

    owner: RodretController
    direction: str
    timeout: asyncio.TimerHandle | None = None


class MatterLight:
    """Serialize commands and track one active movement for a Matter light."""

    def __init__(self, hass: HomeAssistant, entity_id: str) -> None:
        self.hass = hass
        self.entity_id = entity_id
        self.lock = asyncio.Lock()
        self.movement: Movement | None = None

    async def async_call(self, domain: str, action: str, **data: str | int) -> None:
        """Call a Home Assistant action for this light."""
        await self.hass.services.async_call(
            domain,
            action,
            {ATTR_ENTITY_ID: self.entity_id, **data},
            blocking=True,
        )

    async def async_start(self, owner: RodretController, direction: str) -> None:
        """Start movement, stopping any previous gesture first."""
        if self.movement is not None:
            if (
                self.movement.owner is owner
                and self.movement.direction == direction
                and self.movement.timeout is not None
            ):
                return
            if not await self.async_stop():
                return

        movement = Movement(owner, direction)
        self.movement = movement
        movement.timeout = self.hass.loop.call_later(
            owner.max_hold, self._schedule_timeout, movement
        )
        try:
            await self.async_call(
                MATTER_LEVEL, "move", direction=direction, rate=owner.rate
            )
        except (HomeAssistantError, TimeoutError):
            # A failed response can still mean the device received Move.
            _LOGGER.exception("Could not start Matter dimming for %s", self.entity_id)
            await self.async_stop()

    async def async_stop(self) -> bool:
        """Stop the current movement, keeping its timeout if the call fails."""
        if (movement := self.movement) is None:
            return True

        try:
            await self.async_call(MATTER_LEVEL, "stop")
        except (HomeAssistantError, TimeoutError):
            _LOGGER.exception("Could not stop Matter dimming for %s", self.entity_id)
            return False

        if movement.timeout is not None:
            movement.timeout.cancel()
        self.movement = None
        return True

    @callback
    def _schedule_timeout(self, movement: Movement) -> None:
        """Queue a stop for this movement only."""
        self.hass.async_create_task(
            self._async_timeout(movement), f"Stop dimming {self.entity_id}"
        )

    async def _async_timeout(self, movement: Movement) -> None:
        """Stop if the remote has not released this hold."""
        async with self.lock:
            if self.movement is movement:
                movement.timeout = None
                await self.async_stop()


class RodretController:
    """Listen to one RODRET's Zigbee2MQTT action messages."""

    def __init__(
        self,
        target: MatterLight,
        rate: int,
        max_hold: int,
        off_override: str | None,
    ) -> None:
        self.target = target
        self.rate = rate
        self.max_hold = max_hold
        self.off_override = off_override
        self.unsubscribe: Callable[[], None] | None = None
        self.closed = False

    async def async_message(self, message: mqtt.ReceiveMessage) -> None:
        """Handle a fresh MQTT action in arrival order."""
        if message.retain or self.closed:
            return
        try:
            payload = json.loads(message.payload)
        except (ValueError, TypeError):
            return
        action = payload.get("action") if isinstance(payload, dict) else None
        if not isinstance(action, str) or action not in RODRET_ACTIONS:
            return

        target = self.target
        async with target.lock:
            if self.closed:
                return
            if action == "brightness_stop":
                if target.movement is not None and target.movement.owner is self:
                    await target.async_stop()
            elif action in DIRECTIONS:
                await target.async_start(self, DIRECTIONS[action])
            elif await target.async_stop():
                await self._async_tap(action)

    async def _async_tap(self, action: str) -> None:
        """Turn the light on or off, or launch the configured OFF action."""
        try:
            if action == "off" and self.off_override:
                domain = self.off_override.split(".", 1)[0]
                await self.target.hass.services.async_call(
                    domain,
                    SERVICE_TURN_ON,
                    {ATTR_ENTITY_ID: self.off_override},
                    blocking=False,
                )
                return
            await self.target.async_call(
                "light", SERVICE_TURN_ON if action == "on" else SERVICE_TURN_OFF
            )
        except (HomeAssistantError, TimeoutError):
            _LOGGER.exception("Could not run RODRET %s action", action)

    async def async_close(self, _event: Event | None = None) -> None:
        """Remove the MQTT listener and stop movement we started."""
        if self.closed:
            return
        self.closed = True
        if self.unsubscribe is not None:
            self.unsubscribe()
        async with self.target.lock:
            movement = self.target.movement
            if movement is not None and movement.owner is self:
                await self.target.async_stop()
