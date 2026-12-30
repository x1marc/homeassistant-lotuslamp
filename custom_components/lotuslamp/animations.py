"""Effects that Home Assistant plays itself by sending one colour after another.

The lamps only have a few effects of their own. These work with every colour lamp,
but keep the Bluetooth connection open while they run.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
import random
from typing import NamedTuple

type Color = tuple[int, int, int]


class Step(NamedTuple):
    """Fade to a colour, then keep it. The times are seconds at normal speed."""

    color: Color
    fade: float
    hold: float = 0


# Gets the colour chosen by the user. An animation that ends keeps its last colour.
type Animation = Callable[[Color], Iterator[Step]]

_BLACK: Color = (0, 0, 0)


def scale(color: Color, factor: float) -> Color:
    """Return a darker version of a colour."""
    red, green, blue = (round(value * factor) for value in color)
    return red, green, blue


def mix(start: Color, end: Color, share: float) -> Color:
    """Return the colour between two others, a share of 1 is the end."""
    red, green, blue = (
        round(a + (b - a) * share) for a, b in zip(start, end, strict=True)
    )
    return red, green, blue


def _cycle(*steps: Step) -> Animation:
    """Repeat the same steps."""

    def play(base: Color) -> Iterator[Step]:
        while True:
            yield from steps

    return play


def _once(*steps: Step) -> Animation:
    """Play the steps a single time."""
    return lambda base: iter(steps)


def _wander(
    colors: tuple[Color, ...], fade: tuple[float, float], hold: float = 0
) -> Animation:
    """Fade between the colours in random order."""

    def play(base: Color) -> Iterator[Step]:
        color: Color | None = None
        while True:
            color = random.choice([other for other in colors if other != color])
            yield Step(color, random.uniform(*fade), hold)

    return play


def _flicker(color: Color, lowest: float, calm: float) -> Animation:
    """Flicker like a flame; calm is how likely it burns steadily for a moment."""

    def play(base: Color) -> Iterator[Step]:
        while True:
            if random.random() < calm:
                yield Step(
                    scale(color, random.uniform(0.85, 1)), 0.6, random.uniform(0.5, 2)
                )
            else:
                yield Step(
                    scale(color, random.uniform(lowest, 1)), random.uniform(0.1, 0.4)
                )

    return play


def _breathing(base: Color) -> Iterator[Step]:
    """Slowly dim and brighten the chosen colour."""
    while True:
        yield Step(scale(base, 0.08), 2.5, 0.3)
        yield Step(base, 2.5, 0.3)


def _heartbeat(base: Color) -> Iterator[Step]:
    """Two quick beats and a pause in the chosen colour."""
    dark = scale(base, 0.1)
    while True:
        yield Step(base, 0.2)
        yield Step(dark, 0.3)
        yield Step(base, 0.2)
        yield Step(dark, 0.4, 0.8)


def _thunderstorm(base: Color) -> Iterator[Step]:
    """Dark blue night with lightning."""
    night = (4, 6, 30)
    while True:
        yield Step(night, 0.5, random.uniform(2, 9))
        for _ in range(random.randint(1, 4)):
            yield Step((220, 230, 255), 0, 0.1)
            yield Step(night, 0, random.uniform(0.1, 0.4))


def _television(base: Color) -> Iterator[Step]:
    """Look like somebody is watching television."""
    while True:
        color = random.choice(
            [(120, 150, 255), (200, 210, 255), (255, 200, 150), (90, 110, 200)]
        )
        for _ in range(random.randint(1, 5)):
            yield Step(
                scale(color, random.uniform(0.3, 1)),
                random.choice([0, 0, 0.5]),
                random.uniform(0.3, 2.5),
            )


ANIMATIONS: dict[str, Animation] = {
    "breathing": _breathing,
    "heartbeat": _heartbeat,
    "candle": _flicker((255, 100, 10), 0.55, 0.4),
    "fireplace": _flicker((255, 60, 0), 0.3, 0.1),
    "rainbow": _cycle(
        Step((255, 0, 0), 5),
        Step((255, 255, 0), 5),
        Step((0, 255, 0), 5),
        Step((0, 255, 255), 5),
        Step((0, 0, 255), 5),
        Step((255, 0, 255), 5),
    ),
    "aurora": _wander(
        ((0, 255, 90), (0, 200, 160), (0, 90, 200), (90, 0, 200), (20, 255, 40)), (3, 7)
    ),
    "ocean": _wander(
        ((0, 40, 255), (0, 120, 255), (0, 200, 220), (0, 10, 120)), (2, 5)
    ),
    "forest": _wander(((0, 160, 20), (60, 200, 0), (0, 90, 30), (140, 180, 0)), (3, 7)),
    "lava": _wander(((255, 20, 0), (255, 80, 0), (160, 0, 0), (255, 40, 20)), (1.5, 4)),
    "romance": _wander(
        ((255, 0, 40), (255, 0, 120), (160, 0, 60), (255, 40, 60)), (3, 6), 1
    ),
    "pastel": _wander(
        (
            (255, 140, 160),
            (140, 200, 255),
            (170, 255, 170),
            (255, 220, 130),
            (210, 150, 255),
        ),
        (4, 7),
        2,
    ),
    "party": _wander(
        (
            (255, 0, 0),
            (0, 255, 0),
            (0, 0, 255),
            (255, 255, 0),
            (255, 0, 255),
            (0, 255, 255),
        ),
        (0, 0),
        0.4,
    ),
    "christmas": _cycle(
        Step((255, 0, 0), 1.5, 2),
        Step((0, 255, 0), 1.5, 2),
        Step((255, 150, 40), 1.5, 2),
    ),
    "halloween": _wander(((255, 70, 0), (120, 0, 200), (40, 160, 0)), (0.5, 2), 1),
    "police": _cycle(
        Step((0, 0, 255), 0, 0.2),
        Step(_BLACK, 0, 0.1),
        Step((0, 0, 255), 0, 0.2),
        Step((255, 0, 0), 0, 0.2),
        Step(_BLACK, 0, 0.1),
        Step((255, 0, 0), 0, 0.2),
    ),
    "thunderstorm": _thunderstorm,
    "television": _television,
    # About ten minutes at normal speed, then the last colour stays
    "sunrise": _once(
        Step((8, 0, 0), 0),
        Step((90, 10, 0), 150),
        Step((255, 70, 0), 180),
        Step((255, 150, 50), 150),
        Step((255, 210, 150), 120),
    ),
    "sunset": _once(
        Step((255, 180, 90), 0),
        Step((255, 90, 10), 180),
        Step((180, 20, 10), 180),
        Step((60, 0, 20), 150),
        Step((10, 0, 8), 90),
    ),
}


def speed_factor(percent: float) -> float:
    """Convert the speed of 0 to 100 % to a factor of 1/4 to 4; 50 % is normal."""
    return 4 ** ((percent - 50) / 50)


def frames(
    animation: Animation, base: Color, tick: float, speed: Callable[[], float]
) -> Iterator[tuple[Color, float]]:
    """Return colours and how long to wait after each of them.

    The speed is read again and again, so it can change while a fade runs.
    """
    current = base
    for step in animation(base):
        start, elapsed = current, 0.0
        while (elapsed := elapsed + tick * speed_factor(speed())) < step.fade:
            current = mix(start, step.color, elapsed / step.fade)
            yield current, tick
        current = step.color
        remaining = step.hold
        yield current, tick
        # Short waits, so that a new speed also takes effect during a pause
        remaining -= tick * speed_factor(speed())
        while remaining > 0:
            wait = min(1.0, remaining / speed_factor(speed()))
            yield current, wait
            remaining -= wait * speed_factor(speed())
