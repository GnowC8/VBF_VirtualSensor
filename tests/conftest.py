"""Fixtures use the installed package, never source-path modifications."""

import pytest

from bowlfeeder.core.models import (
    FrameGeometry,
    FramePacket,
    FrameStamp,
    PixelFormat,
    TimestampBasis,
)


@pytest.fixture
def stamp():
    return FrameStamp("run", "session", "source", 0, 0.0, TimestampBasis.SYNTHETIC, 1)


@pytest.fixture
def frame(stamp):
    geometry = FrameGeometry(2, 2, PixelFormat.BGR8)
    return FramePacket(stamp, geometry, bytes(12))
