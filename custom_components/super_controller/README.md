# Super Controller

Super Controller maps physical remote gestures to Home Assistant actions. Its controller
profiles and per-gesture overrides are inspired by
[ControllerX](https://xaviml.github.io/controllerx/).

The first profile connects an **IKEA RODRET E2201** paired with **Zigbee2MQTT**
to one Matter light. Home Assistant's MQTT integration receives the remote's
actions. The [Matter Level Control integration](../matter_level) sends native
Move and Stop commands to the light.

## Development setup

Copy this `super_controller` directory into Home Assistant's `custom_components`
directory. Configure MQTT and Matter Level Control in **Settings → Devices & services**.
After restarting Home Assistant, add **Super Controller**. Enter the remote's
Zigbee2MQTT device topic, for example `zigbee2mqtt/Kitchen RODRET`, and select
the Matter light.

| Gesture | Default action |
| --- | --- |
| Tap ON | Turn on the light |
| Tap OFF | Turn off the light |
| Hold ON | Start brightening |
| Hold OFF | Start dimming |
| Release either hold | Stop dimming |

Start with the light on when testing hold-to-dim. The target must support
Matter Level Control Move and Stop. In **Configure**, you can change the light,
adjust the movement rate and hold timeout, or select a scene or script for an
OFF tap. The hold timeout defaults to 10 seconds and requests a Stop if the
release message is missed.

The development branch contains the component for manual testing. The repository's
HACS package is Matter Level Control.
