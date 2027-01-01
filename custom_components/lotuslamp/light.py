"""Light of LotusLamp X lamps."""

from __future__ import annotations

import asyncio
from contextlib import suppress
import logging
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_MODE,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_EFFECT,
    ATTR_RGB_COLOR,
    ATTR_TRANSITION,
    ATTR_WHITE,
    EFFECT_OFF,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import LotusLampConfigEntry, protocol
from .animations import ANIMATIONS, Color, frames, mix
from .const import MAX_KELVIN, MIN_KELVIN
from .device import LampError
from .effects import effects_for
from .entity import LotusLampEntity, log_lamp_errors
from .protocol import Kind

PARALLEL_UPDATES = 1

_LOGGER = logging.getLogger(__name__)

# Time between two colours of an animation, on top of the time to send one
_ANIMATION_TICK = 0.1
_ANIMATION_RETRY = 10


_COLOR_MODES = {
    Kind.WHITE: {ColorMode.BRIGHTNESS},
    Kind.WHITE_CT: {ColorMode.COLOR_TEMP},
    Kind.RGB: {ColorMode.RGB},
    Kind.RGBW: {ColorMode.RGB, ColorMode.WHITE},
    Kind.RGBCCT: {ColorMode.RGB, ColorMode.COLOR_TEMP},
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LotusLampConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the light."""
    async_add_entities([LotusLampLight(entry)])


def _to_percent(value: int) -> int:
    """Convert a brightness of 1 to 255; the lamp must not go dark at 1."""
    return max(1, round(value * 100 / 255))


def _mix_level(start: int, end: int, share: float) -> int:
    """Return the brightness between two others, in steps that look equal.

    The eye sees small differences much better in the dark.
    """
    return round((start**0.5 + (end**0.5 - start**0.5) * share) ** 2)


class LotusLampLight(LotusLampEntity, RestoreEntity, LightEntity):
    """The lamp. It does not report its state, so the last command counts."""

    _attr_name = None
    _attr_translation_key = "lamp"
    _attr_assumed_state = True
    _attr_min_color_temp_kelvin = MIN_KELVIN
    _attr_max_color_temp_kelvin = MAX_KELVIN

    def __init__(self, entry: LotusLampConfigEntry) -> None:
        """Set the abilities of the model."""
        super().__init__(entry)
        self._entry = entry
        self._animation_task: asyncio.Task[None] | None = None
        self._fade_task: asyncio.Task[None] | None = None
        self._switching_off = False
        # What was sent last, in the middle of a transition it is not the target
        self._shown_percent = 100
        self._shown_rgb: Color | None = None
        model = self._device.model
        self._attr_unique_id = self._device.address
        modes = _COLOR_MODES[model.kind]
        self._attr_supported_color_modes = modes
        self._attr_color_mode = ColorMode.RGB if model.has_color else next(iter(modes))
        self._attr_brightness = 255
        if model.has_color:
            self._attr_rgb_color = (255, 255, 255)
        if ColorMode.COLOR_TEMP in modes:
            self._attr_color_temp_kelvin = MAX_KELVIN
        self._effects = effects_for(model)
        self._attr_supported_features = LightEntityFeature.TRANSITION
        if model.has_color:
            self._attr_supported_features |= LightEntityFeature.EFFECT
            self._attr_effect_list = [EFFECT_OFF, *ANIMATIONS, *self._effects]
            self._attr_effect = EFFECT_OFF

    async def async_added_to_hass(self) -> None:
        """Restore the last known state."""
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is None:
            return
        attributes = last.attributes
        self._attr_is_on = last.state == STATE_ON
        if not self._attr_is_on:
            return  # Home Assistant only keeps the attributes of lights that are on
        if (mode := attributes.get(ATTR_COLOR_MODE)) in (
            self._attr_supported_color_modes or ()
        ):
            self._attr_color_mode = ColorMode(mode)
        if brightness := attributes.get(ATTR_BRIGHTNESS):
            self._attr_brightness = brightness
            self._shown_percent = _to_percent(brightness)
        if self._attr_color_mode is ColorMode.RGB and (
            color := attributes.get(ATTR_RGB_COLOR)
        ):
            self._attr_rgb_color = self._shown_rgb = (color[0], color[1], color[2])
        if self._attr_color_mode is ColorMode.COLOR_TEMP and (
            kelvin := attributes.get(ATTR_COLOR_TEMP_KELVIN)
        ):
            self._attr_color_temp_kelvin = kelvin
        if (effect := attributes.get(ATTR_EFFECT)) in (self._attr_effect_list or ()):
            self._attr_effect = effect
        if self._attr_effect in ANIMATIONS:
            self._start_animation(self._attr_effect)

    async def async_will_remove_from_hass(self) -> None:
        """Stop sending colours."""
        await self._async_stop_animation()
        await self._async_stop_fade()
        if self._switching_off:
            with suppress(LampError):
                await self._device.async_send(protocol.power(self._device.model, False))
        await super().async_will_remove_from_hass()

    def _start_animation(self, name: str) -> None:
        """Play an animation in the background."""
        self._device.animating = True
        self._animation_task = self._entry.async_create_background_task(
            self.hass, self._async_animate(name), f"{self.entity_id} {name}"
        )

    async def _async_stop_animation(self) -> None:
        """Stop the animation and wait until its last command is through."""
        task, self._animation_task = self._animation_task, None
        self._device.animating = False
        if task is not None:
            task.cancel()
            await asyncio.wait([task])

    async def _async_animate(self, name: str) -> None:
        """Send the colours of an animation until it ends or is cancelled."""
        sent = None
        for color, wait in frames(
            ANIMATIONS[name],
            self._attr_rgb_color or (255, 255, 255),
            _ANIMATION_TICK + self._device.model.stream_pause,
            lambda: self._device.effect_speed,
        ):
            if color != sent:
                try:
                    await self._device.async_send(
                        protocol.rgb(self._device.model, *color), stream=True
                    )
                except LampError as err:
                    _LOGGER.debug("%s: animation interrupted: %s", name, err)
                    wait = _ANIMATION_RETRY
                else:
                    sent = self._shown_rgb = color
                    wait -= self._device.model.stream_pause
            await asyncio.sleep(max(0, wait))

    async def _async_stop_fade(self) -> bool:
        """Stop a transition and return whether there was one."""
        task, self._fade_task = self._fade_task, None
        if task is None or task.done():
            return False
        task.cancel()
        await asyncio.wait([task])
        return True

    def _start_fade(
        self, percent: int, rgb: Color | None, seconds: float, switch_off: bool = False
    ) -> None:
        """Change the brightness and colour slowly in the background."""
        self._switching_off = switch_off
        self._fade_task = self._entry.async_create_background_task(
            self.hass,
            self._async_fade(percent, rgb, seconds, switch_off),
            f"{self.entity_id} transition",
        )

    async def _async_fade(
        self, percent: int, rgb: Color | None, seconds: float, switch_off: bool
    ) -> None:
        """Send the steps of a transition.

        They follow the clock: with a slow connection there are fewer of them, but it
        does not take longer.
        """
        model = self._device.model
        loop = self.hass.loop
        tick = max(1 / self._device.step_rate, 2 * model.stream_pause)
        start = loop.time()
        start_percent, start_rgb = self._shown_percent, self._shown_rgb
        share = 0.0
        # Milliseconds since the start at which each step was sent, and how long it took
        sent_at: list[int] = []
        took: list[int] = []
        self._device.last_transition = {
            "seconds": seconds,
            "steps_per_second": self._device.step_rate,
            "sent_at_ms": sent_at,
            "took_ms": took,
        }
        while share < 1:
            # Even distances, no matter how long it took to send the step before
            elapsed = loop.time() - start
            await asyncio.sleep(tick - elapsed % tick)
            share = min(1, (loop.time() - start) / seconds)
            level = _mix_level(start_percent, percent, share)
            color = mix(start_rgb, rgb, share) if start_rgb and rgb else rgb
            commands = []
            if level != self._shown_percent:
                commands += self._level_frames(self._attr_color_mode, level)
            if color and color != self._shown_rgb:
                commands.append(protocol.rgb(model, *color))
            if not commands:
                continue
            before = loop.time()
            sent_at.append(round((before - start) * 1000))
            # Noted before sending: a new command may interrupt the pause afterwards, and
            # its transition must go on from this step and not from the one before
            shown = self._shown_percent, self._shown_rgb
            self._shown_percent = level
            self._shown_rgb = color or self._shown_rgb
            try:
                await self._device.async_send(*commands, stream=True)
            except LampError as err:
                # The next step makes up for it
                _LOGGER.debug("Step of a transition failed: %s", err)
                took.append(-1)
                self._shown_percent, self._shown_rgb = shown
            else:
                took.append(round((loop.time() - before) * 1000))
        if not switch_off:
            # Once more with a normal pause, the lamp may have missed the last step
            commands = []
            if percent != start_percent:
                commands += self._level_frames(self._attr_color_mode, percent)
            if rgb:
                commands.append(protocol.rgb(model, *rgb))
            try:
                await self._device.async_send(*commands)
            except LampError as err:
                _LOGGER.debug("End of a transition failed: %s", err)
            else:
                self._shown_percent = percent
                self._shown_rgb = rgb or self._shown_rgb
        if switch_off:
            try:
                await self._device.async_send(protocol.power(model, False))
            except LampError as err:
                _LOGGER.warning("The lamp could not be switched off: %s", err)
                self._attr_is_on = True
                self.async_write_ha_state()
            self._switching_off = False

    def _level_frames(self, mode: ColorMode | str | None, percent: int) -> list[bytes]:
        """Return the frames that set the brightness."""
        model = self._device.model
        frames_ = [protocol.brightness(model, percent)]
        if mode == ColorMode.WHITE and self._attr_effect in (None, EFFECT_OFF):
            frames_.append(protocol.white(model, percent))
        return frames_

    def _steady_frame(
        self,
        mode: ColorMode | str | None,
        rgb: Color | None,
        kelvin: int | None,
        percent: int,
    ) -> bytes | None:
        """Return the frame that shows a steady colour or white."""
        model = self._device.model
        if mode == ColorMode.RGB and rgb:
            return protocol.rgb(model, *rgb)
        if mode == ColorMode.COLOR_TEMP and kelvin:
            share = (kelvin - MIN_KELVIN) / (MAX_KELVIN - MIN_KELVIN)
            return protocol.color_temperature(model, round(min(1, max(0, share)) * 100))
        if mode == ColorMode.WHITE:
            return protocol.white(model, percent)
        return None

    @log_lamp_errors
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch on and apply the wanted colour, brightness or effect."""
        model = self._device.model
        mode = self._attr_color_mode
        rgb = self._attr_rgb_color
        kelvin = self._attr_color_temp_kelvin
        effect = previous_effect = self._attr_effect
        brightness = kwargs.get(ATTR_BRIGHTNESS, self._attr_brightness or 255)
        seconds: float = kwargs.get(ATTR_TRANSITION, self._device.transition)

        # A brightness of 0 is a switch off, Home Assistant handles that itself.
        steady = True
        if ATTR_RGB_COLOR in kwargs:
            mode, rgb = ColorMode.RGB, kwargs[ATTR_RGB_COLOR]
        elif ATTR_COLOR_TEMP_KELVIN in kwargs:
            mode, kelvin = ColorMode.COLOR_TEMP, kwargs[ATTR_COLOR_TEMP_KELVIN]
        elif ATTR_WHITE in kwargs:
            mode, brightness = ColorMode.WHITE, kwargs[ATTR_WHITE]
        else:
            steady = kwargs.get(ATTR_EFFECT) == EFFECT_OFF
        wanted = None if steady else kwargs.get(ATTR_EFFECT)
        if steady and model.has_color:
            effect = EFFECT_OFF
        elif wanted is not None:
            effect = wanted

        # A lamp that is on, or still fading out, changes from what it shows now
        fading = await self._async_stop_fade()
        lit = bool(self._attr_is_on) or fading
        self._switching_off = False
        target = _to_percent(brightness)
        if not lit and seconds > 0:
            self._shown_percent = 1
        fade_level = seconds > 0 and target != self._shown_percent
        fade_color = (
            seconds > 0
            and lit
            and mode == self._attr_color_mode == ColorMode.RGB
            and effect == EFFECT_OFF
            and (previous_effect == EFFECT_OFF or previous_effect in ANIMATIONS)
            and self._shown_rgb is not None
            and self._shown_rgb != rgb
        )
        level = self._shown_percent if fade_level else target

        # Always sent: the remote control may have switched the lamp off.
        commands = [protocol.power(model, True)]
        if not lit or level != self._shown_percent or ATTR_BRIGHTNESS in kwargs:
            commands.append(protocol.brightness(model, level))
        if steady and not fade_color:
            if frame := self._steady_frame(mode, rgb, kelvin, level):
                commands.append(frame)
        elif wanted in self._effects:
            commands.append(protocol.effect(model, self._effects[wanted]))
            # Some lamps start every effect with their own speed
            commands.append(protocol.speed(model, self._device.effect_speed))

        # A change of the brightness alone does not disturb a running animation
        playing = self._animation_task is not None
        restart = effect in ANIMATIONS and (not playing or ATTR_EFFECT in kwargs)
        stop = playing and (restart or effect not in ANIMATIONS)
        if stop:
            await self._async_stop_animation()
        try:
            # Transitions start without a delay, which also matters when the user drags
            # over the colour wheel and a new colour comes all the time. Only switching
            # on and effects need the normal pause.
            stream = (fade_level or fade_color) and wanted not in self._effects
            if stream and not lit:
                await self._device.async_send(commands.pop(0))
            await self._device.async_send(*commands, stream=stream)
        except LampError:
            if stop and previous_effect is not None:
                self._start_animation(previous_effect)
            raise

        self._shown_percent = level
        if steady and mode == ColorMode.RGB and not fade_color:
            self._shown_rgb = rgb
        elif wanted in self._effects:
            self._shown_rgb = None
        self._attr_is_on = True
        self._attr_color_mode = mode
        self._attr_rgb_color = rgb
        self._attr_color_temp_kelvin = kelvin
        self._attr_brightness = brightness
        self._attr_effect = effect
        if restart and effect is not None:
            self._start_animation(effect)
        if fade_level or fade_color:
            self._start_fade(target, rgb if fade_color else None, seconds)
        self.async_write_ha_state()

    @log_lamp_errors
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch off, after fading out if there is a transition."""
        model = self._device.model
        seconds: float = kwargs.get(ATTR_TRANSITION, self._device.transition)
        # First stop the animation, its next colour could switch the lamp on again
        playing = self._animation_task is not None
        await self._async_stop_animation()
        await self._async_stop_fade()
        fade = bool(self._attr_is_on) and seconds > 0 and self._shown_percent > 1
        try:
            # The first step is sent here, so that a missing connection is reported
            if fade:
                level = self._shown_percent - 1
                await self._device.async_send(
                    *self._level_frames(self._attr_color_mode, level), stream=True
                )
                self._shown_percent = level
            else:
                await self._device.async_send(protocol.power(model, False))
        except LampError:
            if playing and self._attr_effect is not None:
                self._start_animation(self._attr_effect)
            raise
        self._switching_off = False
        if fade:
            self._start_fade(1, None, seconds, switch_off=True)
        self._attr_is_on = False
        self.async_write_ha_state()
