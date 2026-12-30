"""Names and command frames of LotusLamp X lamps, as used by the Android app 5.23.04.

This module knows nothing about Home Assistant or Bluetooth.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, IntEnum
import os

CHARACTERISTIC_UUID = "0000fff3-0000-1000-8000-00805f9b34fb"

# Lamps with this marker in their name expect some commands encrypted.
_ENCRYPTED_MARKER = "ELK-*"
_ENCRYPTION_KEY = bytes.fromhex("2a7fc19433de45e08b115ca609f27db8")

# These names stand for the same lamps with "-" instead of "#".
_HASH_ALIASES = ("ELK#BLEDOM", "ELK#BLEDOB", "ELK#BLEDWM", "ELK#BLEDWCTM")


class Kind(Enum):
    """What the LEDs of a lamp can do."""

    WHITE = "white"
    WHITE_CT = "white_ct"
    RGB = "rgb"
    RGBW = "rgbw"
    RGBCCT = "rgbcct"


@dataclass(frozen=True, slots=True)
class Model:
    """Abilities of a lamp, derived from its Bluetooth name."""

    kind: Kind
    addressable: bool = False
    encrypted: bool = False
    # Pause after each command in seconds; some controllers drop faster ones.
    settle_time: float = 0.1
    # The same for the many small steps of a transition, where a lost one is no harm.
    # The app sends colours to music at this pace.
    stream_pause: float = 0.01
    # The order of the red, green and blue channels can be changed.
    channel_order: bool = False
    # ELK-BLEDOMB has a few other effects.
    bledomb: bool = False

    @property
    def has_color(self) -> bool:
        """Return whether the lamp has coloured LEDs."""
        return self.kind in (Kind.RGB, Kind.RGBW, Kind.RGBCCT)


class Command(IntEnum):
    """Command numbers of the 9 byte frames."""

    BRIGHTNESS = 0x01
    SPEED = 0x02
    MODE = 0x03
    POWER = 0x04
    COLOR = 0x05
    CHANNEL_ORDER = 0x81
    CLOCK = 0x83


_LENGTH_FIELD = {Command.BRIGHTNESS: 4, Command.CLOCK: 6}
_ENCRYPTED_COMMANDS = (Command.POWER, Command.MODE, Command.BRIGHTNESS)

# These only listen to broadcasts, they accept no connection.
_BROADCAST_ONLY = ("ELK_BULB1", "ELK_BULB2", "ELK_BTCWCT", "ELK_TA")

# Checked from top to bottom, the first match wins.
_KINDS: tuple[tuple[Kind, tuple[str, ...]], ...] = (
    (
        Kind.RGB,
        (
            "ELK-BULB3",
            "ELK~BULB3",
            "ELK-BLEDO",
            "ELK~BLEDO",
            "ELK-BLEDD",
            "ELK-Sunset Lamp",
            "LED LIGHT STRIP",
            "ELK-EMC",
        ),
    ),
    (
        Kind.RGBCCT,
        ("ELK-BULB5", "ELK~BULB5", "ELK-BLEDWCT", "ELK~BLEDWCT", "ELK-BLEDWCF"),
    ),
    (
        Kind.RGBW,
        (
            "ELK-BULB4",
            "ELK~BULB4",
            "ELK-BLEDW",
            "ELK~BLEDW",
            "YD-BLEDW",
            "ELK-BLEDCTM",
            "HX6-BLEDWB",
        ),
    ),
    (
        Kind.WHITE_CT,
        (
            "ELK-BTCWCT",
            "ELK~BTCWCT",
            "ELK-BTHWCT",
            "ELK-BULB2",
            "ELK#BULB2",
            "ELK-BTCWCLB",
        ),
    ),
    (Kind.WHITE, ("ELK-BTCW", "ELK_BTCW", "ELK~BTCW", "ELK-BTHW", "ELK-BULB1")),
    # The app does not tell these apart; they are colour lamps in practice.
    (Kind.RGB, ("ELK-BLED", "ELK~BLED", "ELK-BULB")),
)

_ADDRESSABLE = (
    "MELK-O",
    "MELK~O",
    "MELK#OA",
    "MELK#OC",
    "MELK#OD",
    "MELK-EMC",
    "MELK-JC10",
    "ELBU-O",
)
_ADDRESSABLE_WHITE = ("W", "OA10CT", "OF10CT", "OA10CL", "OD10CL", "OC10CTA")


_FIXED_CHANNEL_ORDER = ("ELK-BULB", "ELK~BULB", "ELK-BLEDOMA", "ELK~BLEDOMA")


def _base_name(name: str) -> str:
    """Remove the markers that do not change what a lamp can do."""
    name = name.strip().replace(_ENCRYPTED_MARKER, "ELK-")
    alias = name.split(" ", 1)[0].removesuffix("+")
    return alias.replace("#", "-") if alias in _HASH_ALIASES else name


def model_from_name(name: str | None) -> Model | None:
    """Return the model for a Bluetooth name, None if it is not supported."""
    if not name:
        return None
    encrypted = _ENCRYPTED_MARKER in name
    base = _base_name(name)
    if base.startswith(_BROADCAST_ONLY):
        return None
    for kind, prefixes in _KINDS:
        if base.startswith(prefixes):
            slow = base.startswith("ELK-BLEDD")
            return Model(
                kind,
                encrypted=encrypted,
                settle_time=0.3 if slow else 0.1,
                stream_pause=0.3 if slow else 0.01,
                channel_order=kind not in (Kind.WHITE, Kind.WHITE_CT)
                and not base.startswith(_FIXED_CHANNEL_ORDER),
                bledomb=base.startswith("ELK-BLEDOMB"),
            )
    if base.startswith(_ADDRESSABLE):
        # The part after a space is a serial number, not the model.
        model = base.split(" ", 1)[0]
        kind = Kind.RGB
        if any(part in model for part in ("WCT", "WCF", "WCL")):
            kind = Kind.RGBCCT
        elif any(part in model for part in _ADDRESSABLE_WHITE):
            kind = Kind.RGBW
        return Model(kind, addressable=True, encrypted=encrypted, channel_order=True)
    return None


def _encrypt(frame: bytes, nonce: bytes) -> bytes:
    """Encrypt a 9 byte frame with 12 random bytes, like the app does."""
    cipher = bytes(
        value
        ^ (nonce[i] * 27 & 0xFF)
        ^ (nonce[(i + 3) % 12] + 55 & 0xFF)
        ^ (nonce[(i + 7) % 12] >> 2)
        ^ (i * 85 & 0xFF)
        for i, value in enumerate(frame)
    )
    return cipher + bytes(
        value ^ key for value, key in zip(nonce, _ENCRYPTION_KEY, strict=False)
    )


def build_frame(
    model: Model,
    command: Command,
    *parameters: int,
    random_bytes: Callable[[int], bytes] = os.urandom,
) -> bytes:
    """Build a frame; unused parameters are 0xFF, the last one is 0x00."""
    body = bytes(parameters)
    body += b"\xff\xff\xff\xff\x00"[len(body) :]
    frame = bytes((_LENGTH_FIELD.get(command, 7), command)) + body
    if model.encrypted and command in _ENCRYPTED_COMMANDS:
        return _encrypt(b"\xaa" + frame + b"\x55", random_bytes(12))
    return b"\x7e" + frame + b"\xef"


def power(model: Model, on: bool) -> bytes:
    """Switch the lamp on or off."""
    return build_frame(model, Command.POWER, 0xFF if on else 0, 0, int(on), 2, 1)


def brightness(model: Model, percent: int) -> bytes:
    """Set the brightness, 1 to 100."""
    return build_frame(model, Command.BRIGHTNESS, percent, 0, 0xFF, 2, 1)


def rgb(model: Model, red: int, green: int, blue: int) -> bytes:
    """Show a colour."""
    return build_frame(model, Command.COLOR, 3, red, green, blue, 0x10)


def white(model: Model, percent: int) -> bytes:
    """Show the white LEDs with a brightness of 1 to 100."""
    return build_frame(model, Command.COLOR, 1, percent, 0xFF, 2, 1)


def color_temperature(model: Model, cold_percent: int) -> bytes:
    """Mix warm and cold white, 0 is only warm and 100 only cold."""
    return build_frame(model, Command.COLOR, 2, 100 - cold_percent, cold_percent, 2, 1)


def effect(model: Model, number: int) -> bytes:
    """Start a built-in effect."""
    return build_frame(model, Command.MODE, number, 6 if model.addressable else 3)


def speed(model: Model, percent: int) -> bytes:
    """Set the speed of the effects, 0 to 100."""
    return build_frame(model, Command.SPEED, percent)


def channel_order(model: Model, order: str) -> bytes:
    """Tell the lamp how its colours are wired, for example "grb"."""
    return build_frame(
        model, Command.CHANNEL_ORDER, *("rgb".index(color) + 1 for color in order)
    )


def clock(model: Model, hour: int, minute: int, second: int, weekday: int) -> bytes:
    """Set the clock; Sunday is weekday 0."""
    return build_frame(model, Command.CLOCK, hour, minute, second, weekday)
