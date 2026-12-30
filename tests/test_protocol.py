"""Tests of names and frames."""

import pytest

from custom_components.lotuslamp import protocol
from custom_components.lotuslamp.effects import effects_for
from custom_components.lotuslamp.protocol import Kind, Model, model_from_name

RGB = Model(Kind.RGB)


@pytest.mark.parametrize(
    ("name", "kind", "addressable", "encrypted"),
    [
        ("ELK-BLEDOM 7F", Kind.RGB, False, False),
        ("ELK-BLEDOM", Kind.RGB, False, False),
        ("ELK-BLEDOB+", Kind.RGB, False, False),
        ("ELK~BLEDOM", Kind.RGB, False, False),
        ("ELK#BLEDOM 12", Kind.RGB, False, False),
        ("ELK#BLEDWCTM 12", Kind.RGBCCT, False, False),
        ("ELK-*BLEDOM 7F", Kind.RGB, False, True),
        ("ELK-BLEDDM", Kind.RGB, False, False),
        ("ELK-BULB", Kind.RGB, False, False),
        ("ELK-BLEDWB", Kind.RGBW, False, False),
        ("ELK-BULB2", Kind.WHITE_CT, False, False),
        ("ELK-BTCWCTB", Kind.WHITE_CT, False, False),
        ("ELK-BTCWB", Kind.WHITE, False, False),
        ("MELK-OA10   5F", Kind.RGB, True, False),
        ("MELK-OC21W  5F", Kind.RGBW, True, False),
        ("MELK-OD22WCT", Kind.RGBCCT, True, False),
        ("MELK~OF10", Kind.RGB, True, False),
    ],
)
def test_supported_names(name, kind, addressable, encrypted) -> None:
    """Names are told apart like in the app."""
    model = model_from_name(name)
    assert model is not None
    assert (model.kind, model.addressable, model.encrypted) == (
        kind,
        addressable,
        encrypted,
    )


@pytest.mark.parametrize(
    "name",
    [
        None,
        "",
        "Triones-1",
        "ELK_BULB2",
        "ELK_BTCWCTB",
        "ELK-LAMPL",
        "ELK-FIRES",
        "MELK-TVLed",
        "ELKO",
    ],
)
def test_unsupported_names(name) -> None:
    """Other devices and lamps with a different protocol are refused."""
    assert model_from_name(name) is None


@pytest.mark.parametrize(
    ("frame", "expected"),
    [
        (protocol.power(RGB, True), "7e 07 04 ff 00 01 02 01 ef"),
        (protocol.power(RGB, False), "7e 07 04 00 00 00 02 01 ef"),
        (protocol.brightness(RGB, 50), "7e 04 01 32 00 ff 02 01 ef"),
        (protocol.rgb(RGB, 255, 128, 0), "7e 07 05 03 ff 80 00 10 ef"),
        (protocol.white(RGB, 100), "7e 07 05 01 64 ff 02 01 ef"),
        (protocol.color_temperature(RGB, 30), "7e 07 05 02 46 1e 02 01 ef"),
        (protocol.effect(RGB, 0x8A), "7e 07 03 8a 03 ff ff 00 ef"),
        (protocol.effect(Model(Kind.RGB, True), 1), "7e 07 03 01 06 ff ff 00 ef"),
        (protocol.channel_order(RGB, "rgb"), "7e 07 81 01 02 03 ff 00 ef"),
        (protocol.channel_order(RGB, "grb"), "7e 07 81 02 01 03 ff 00 ef"),
        (protocol.speed(RGB, 100), "7e 07 02 64 ff ff ff 00 ef"),
        (protocol.clock(RGB, 21, 5, 9, 0), "7e 06 83 15 05 09 00 00 ef"),
    ],
)
def test_frames(frame, expected) -> None:
    """Frames match those the app builds."""
    assert frame.hex(" ") == expected


def _decrypt(data: bytes) -> bytes:
    key = bytes.fromhex("2a7fc19433de45e08b115ca609f27db8")
    nonce = [v ^ k for v, k in zip(data[9:], key, strict=False)]
    out = []
    for i in range(9):
        stream = (nonce[i] * 27) & 255
        stream ^= (nonce[(i + 3) % 12] + 55) & 255
        stream ^= (nonce[(i + 7) % 12] >> 2) & 255
        stream ^= (i * 85) & 255
        out.append(data[i] ^ stream)
    return bytes(out)


def test_encryption() -> None:
    """Encrypted lamps get power encrypted, but colours in the clear."""
    model = Model(Kind.RGB, encrypted=True)
    data = protocol.power(model, True)
    assert len(data) == 21
    assert _decrypt(data).hex(" ") == "aa 07 04 ff 00 01 02 01 55"
    assert data != protocol.power(model, True)
    assert protocol.rgb(model, 1, 2, 3).hex(" ") == "7e 07 05 03 01 02 03 10 ef"


def test_effects() -> None:
    """Every kind of lamp has its own effects."""
    assert effects_for(RGB)["seven_color_cross_fade"] == 138
    assert effects_for(Model(Kind.RGB, True))["Magic Forward"] == 1
    assert effects_for(Model(Kind.WHITE)) == {}
    bledomb = effects_for(model_from_name("ELK-BLEDOMB 1"))
    assert bledomb["party_blink"] == 195
    assert "three_color_jumping_change" not in bledomb
    assert "three_color_jumping_change" in effects_for(RGB)


@pytest.mark.parametrize(
    ("name", "possible"),
    [
        ("ELK-BLEDOM 9", True),
        ("MELK-OA10 1", True),
        ("ELK-BLEDOMA", False),
        ("ELK-BULB5", False),
        ("ELK-BTCWB", False),
    ],
)
def test_channel_order(name, possible) -> None:
    """Not every lamp can change the order."""
    assert model_from_name(name).channel_order is possible
