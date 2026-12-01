from dataclasses import FrozenInstanceError, replace

import pytest

from bowlfeeder.core.events import EventKey, PassageEvent
from bowlfeeder.core.models import (
    BoundingBox,
    Classification,
    Detection,
    Detections,
    FramePacket,
    FrameRead,
    ReadStatus,
)


def test_packet_is_owned_and_immutable(frame):
    with pytest.raises(ValueError, match="owned"):
        FramePacket(frame.stamp, frame.geometry, bytearray(12))
    with pytest.raises(ValueError):
        replace(frame, pixels=b"bad size")
    with pytest.raises(FrozenInstanceError):
        frame.pixels = b""


@pytest.mark.parametrize("coordinate", [-1, float("nan"), float("inf")])
def test_invalid_box_coordinate(coordinate):
    with pytest.raises(ValueError):
        BoundingBox(coordinate, 0, 2, 2)


def test_detections_must_fit_declared_pixels(frame):
    item = Detection(BoundingBox(0, 0, 3, 2), 0.9, "screw")
    with pytest.raises(ValueError, match="analysis frame"):
        Detections(frame.stamp, frame.geometry, (item,))


@pytest.mark.parametrize("status", [ReadStatus.TIMEOUT, ReadStatus.END])
def test_timeout_and_eof_cannot_carry_frames(frame, status):
    with pytest.raises(ValueError):
        FrameRead(status, frame)
    with pytest.raises(ValueError):
        FrameRead(ReadStatus.FRAME)


def test_timestamp_and_event_scope(stamp):
    with pytest.raises(ValueError):
        replace(stamp, source_time_s=float("nan"))
    with pytest.raises(ValueError):
        PassageEvent(
            EventKey("other", "1"),
            stamp,
            "t1",
            "outlet",
            "forward",
            Classification.UNKNOWN,
            "manual-v1",
        )
