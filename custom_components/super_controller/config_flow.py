"""Configure a RODRET remote and its Matter light."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import data_entry_flow
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_LIGHT,
    CONF_MAX_HOLD,
    CONF_OFF_OVERRIDE,
    CONF_RATE,
    CONF_TOPIC,
    DEFAULT_MAX_HOLD,
    DEFAULT_RATE,
    DOMAIN,
)

# Match the form schema used by the running Home Assistant version.
_form = getattr(data_entry_flow, "probatio", vol)

SETUP_SCHEMA = _form.Schema(
    {
        _form.Required(
            CONF_TOPIC, description={"suggested_value": "zigbee2mqtt/"}
        ): selector.TextSelector(),
        _form.Required(CONF_LIGHT): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="light", integration="matter")
        ),
    }
)

OPTIONS_SCHEMA = _form.Schema(
    {
        _form.Required(CONF_LIGHT): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="light", integration="matter")
        ),
        _form.Optional(CONF_OFF_OVERRIDE): selector.EntitySelector(
            selector.EntitySelectorConfig(domain=["scene", "script"])
        ),
        _form.Required(CONF_RATE, default=DEFAULT_RATE): selector.NumberSelector(
            selector.NumberSelectorConfig(min=1, max=254, step=1, mode="box")
        ),
        _form.Required(
            CONF_MAX_HOLD, default=DEFAULT_MAX_HOLD
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(min=1, max=60, step=1, mode="box")
        ),
    }
)


class SuperControllerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create one entry per remote MQTT topic."""

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> SuperControllerOptions:
        """Return the controller options flow."""
        return SuperControllerOptions()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set up the RODRET Zigbee2MQTT profile."""
        errors: dict[str, str] = {}
        if user_input is not None:
            topic = user_input[CONF_TOPIC].strip()
            if (
                not topic
                or topic == "zigbee2mqtt/"
                or any(char in topic for char in ("+", "#", "\x00"))
                or len(topic.encode("utf-8")) > 65535
            ):
                errors[CONF_TOPIC] = "invalid_topic"
            else:
                await self.async_set_unique_id(topic)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"RODRET · {topic}",
                    data={**user_input, CONF_TOPIC: topic},
                )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(SETUP_SCHEMA, user_input),
            errors=errors,
        )


class SuperControllerOptions(OptionsFlowWithReload):
    """Edit the target, OFF tap override and hold settings."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Save the controller options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA,
                {**self.config_entry.data, **self.config_entry.options},
            ),
        )
