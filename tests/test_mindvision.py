import ctypes
from types import SimpleNamespace as NS

import pytest

from bowlfeeder.acquisition.mindvision import MindVisionSource
from bowlfeeder.application.camera_preview import preview
from bowlfeeder.core.models import ReadStatus, TimestampBasis


class CameraError(Exception):
    def __init__(self, code):
        self.error_code = code


class SDK:
    CAMERA_MEDIA_TYPE_MONO8 = 1
    CAMERA_MEDIA_TYPE_BGR8 = 3
    CAMERA_STATUS_TIME_OUT = -12
    CameraException = CameraError

    def __init__(self, mono=False, fail=None):
        self.mono, self.fail = mono, fail
        self.calls = []
        self.memory = ctypes.create_string_buffer(bytes(range(12)), 12)

    def CameraEnumerateDevice(self):
        return [NS(GetFriendlyName=lambda: "test camera")]

    def CameraInit(self, *args):
        return 0  # Zero is a valid handle; never test handle truthiness.

    def CameraGetCapability(self, handle):
        return NS(
            sIspCapacity=NS(bMonoSensor=self.mono), sResolutionRange=NS(iWidthMax=2, iHeightMax=2)
        )

    def CameraSetIspOutFormat(self, handle, fmt):
        self.fmt = fmt

    def CameraSetTriggerMode(self, *args):
        pass

    def CameraAlignMalloc(self, *args):
        return ctypes.addressof(self.memory)

    def CameraPlay(self, *args):
        if self.fail == "play":
            raise CameraError(-1)

    def CameraGetImageBuffer(self, *args):
        if self.fail in ("timeout", "disconnect"):
            raise CameraError(-12 if self.fail == "timeout" else -38)
        return 99, NS(iWidth=2, iHeight=2, uiMediaType=self.fmt, uBytes=4 * self.fmt)

    def CameraImageProcess(self, *args):
        if self.fail == "process":
            raise CameraError(-1)

    def CameraFlipFrameBuffer(self, *args):
        self.calls.append("flip")

    def CameraReleaseImageBuffer(self, *args):
        self.calls.append("release")

    def CameraUnInit(self, *args):
        self.calls.append("uninit")

    def CameraAlignFree(self, *args):
        self.calls.append("free")


@pytest.mark.parametrize("mono,size", [(False, 12), (True, 4)])
def test_frame_owns_pixels_after_next_read_and_close(mono, size):
    sdk = SDK(mono)
    source = MindVisionSource(sdk)
    source.open()
    first = source.read().packet
    ctypes.memset(ctypes.addressof(sdk.memory), 255, 12)
    second = source.read().packet
    source.close()
    source.close()
    assert first.pixels == bytes(range(size))
    assert second.pixels == bytes([255]) * size
    assert second.stamp.sequence == 1
    assert first.stamp.timestamp_basis is TimestampBasis.HOST_MONOTONIC
    assert sdk.calls.count("release") == 2
    assert sdk.calls.count("uninit") == sdk.calls.count("free") == 1


@pytest.mark.parametrize("failure", ["process", "play"])
def test_sdk_failure_releases_resources(failure):
    sdk = SDK(fail=failure)
    with pytest.raises(CameraError):
        preview(MindVisionSource(sdk), headless=True, frames=1)
    assert sdk.calls[-2:] == ["uninit", "free"]
    assert ("release" in sdk.calls) == (failure == "process")


def test_timeout_is_not_end_and_disconnect_is_not_timeout():
    sdk = SDK(fail="timeout")
    source = MindVisionSource(sdk)
    source.open()
    assert source.read().status is ReadStatus.TIMEOUT
    source.close()
    sdk.fail = "disconnect"
    with pytest.raises(CameraError):
        preview(MindVisionSource(sdk), headless=True, frames=1)
    assert sdk.calls.count("free") == 2


def test_preview_timeout_limit_closes_source():
    sdk = SDK(fail="timeout")
    with pytest.raises(TimeoutError):
        preview(MindVisionSource(sdk), headless=True, frames=1, max_timeouts=2)
    assert sdk.calls[-2:] == ["uninit", "free"]


def test_headless_reads_requested_frames(caplog):
    sdk = SDK()
    with caplog.at_level("INFO"):
        summary = preview(MindVisionSource(sdk), headless=True, frames=3)
    received = [r for r in caplog.records if r.message == "camera_frame_received"]
    assert [r.fields["sequence"] for r in received] == [0, 1, 2]
    assert [r.fields["frames"] for r in received] == [1, 2, 3]
    assert summary["frames"] == 3
    assert summary["width"] == summary["height"] == 2
    assert sdk.calls[-2:] == ["uninit", "free"]


def test_discovery_network_ping_failure(monkeypatch):
    from bowlfeeder.acquisition import mindvision

    device = NS(
        GetPortType=lambda: "NET-1000M", GetFriendlyName=lambda: "test", GetSn=lambda: "serial"
    )
    sdk = NS(CameraEnumerateDevice=lambda: [device], CameraGigeGetIp=lambda d: ("169.254.33.246",))
    calls = []

    def ping(args, **kwargs):
        calls.append(args)
        return NS(returncode=1)

    monkeypatch.setattr(mindvision.subprocess, "run", ping)
    result = mindvision.discover_cameras(sdk)
    assert not result[0]["reachable"]
    assert calls[0][-1] == "169.254.33.246"
