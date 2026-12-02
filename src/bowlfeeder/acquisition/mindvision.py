"""Direct MindVision SDK acquisition; OpenCV is not used to acquire images."""

import ctypes
import importlib.util
import os
import platform
from pathlib import Path
from time import monotonic_ns
from uuid import uuid4

from bowlfeeder.core.models import (
    FrameGeometry,
    FramePacket,
    FrameRead,
    FrameStamp,
    PixelFormat,
    ReadStatus,
    TimestampBasis,
)


def load_sdk(path: Path, dll_dir: Path | None = None):
    """Load the user's official binding explicitly, without modifying sys.path."""
    path = path.resolve()
    if not path.is_file():
        raise OSError(f"MindVision binding not found: {path}. Specify --sdk-path.")
    directory = library = None
    if os.name == "nt" and dll_dir is not None:
        directory = os.add_dll_directory(str(dll_dir.resolve()))
        name = "MVCAMSDK_X64.dll" if ctypes.sizeof(ctypes.c_void_p) == 8 else "MVCAMSDK.dll"
        try:
            library = ctypes.WinDLL(str(dll_dir.resolve() / name))
        except OSError:
            directory.close()
            raise
    try:
        spec = importlib.util.spec_from_file_location("mindvision_official_mvsdk", path)
        if spec is None or spec.loader is None:
            raise OSError(f"Cannot load SDK binding: {path}")
        sdk = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sdk)
    except BaseException:
        if directory is not None:
            directory.close()
        raise
    # Keep DLL/dependency handles alive for as long as the SDK module is used.
    setattr(sdk, "_bowlfeeder_dll_directory", directory)
    setattr(sdk, "_bowlfeeder_library", library)
    return sdk


class MindVisionSource:
    """One camera, continuous acquisition, owned MONO8/BGR8 frame bytes.

    Time is host receipt time, not sensor exposure time. Sequence counts frames
    read by this adapter; it does not measure device frame loss.
    """

    def __init__(
        self,
        sdk,
        *,
        camera_index=0,
        timeout_ms=1000,
        exposure_us=None,
        run_id: str | None = None,
        max_frames: int = 0,
    ):
        if type(camera_index) is not int or camera_index < 0:
            raise ValueError("camera_index must be a nonnegative integer")
        if type(timeout_ms) is not int or timeout_ms <= 0:
            raise ValueError("timeout_ms must be a positive integer")
        if exposure_us is not None and not 0 < exposure_us < float("inf"):
            raise ValueError("exposure_us must be finite and positive")
        if type(max_frames) is not int or max_frames < 0:
            raise ValueError("max_frames must be a nonnegative integer")
        self.sdk = sdk
        self.camera_index = camera_index
        self.timeout_ms = timeout_ms
        self.exposure_us = exposure_us
        self._max_frames = max_frames
        self._camera = None
        self._buffer = None
        self._buffer_size = 0
        self._sequence = 0
        self._origin_ns = 0
        self._run_id = run_id if run_id is not None else str(uuid4())
        self._session_id = ""
        self.device_name = ""

    def open(self):
        if self._camera is not None:
            raise RuntimeError("camera is already open")
        sdk = self.sdk
        devices = sdk.CameraEnumerateDevice()
        if not devices:
            raise RuntimeError("No MindVision camera found. Check cable, power and driver.")
        if self.camera_index >= len(devices):
            raise ValueError(f"camera_index out of range; found {len(devices)} camera(s)")
        device = devices[self.camera_index]
        self.device_name = device.GetFriendlyName()
        try:
            self._camera = sdk.CameraInit(device, -1, -1)
            cap = sdk.CameraGetCapability(self._camera)
            mono = bool(cap.sIspCapacity.bMonoSensor)
            self._format = PixelFormat.MONO8 if mono else PixelFormat.BGR8
            self._media_type = sdk.CAMERA_MEDIA_TYPE_MONO8 if mono else sdk.CAMERA_MEDIA_TYPE_BGR8
            sdk.CameraSetIspOutFormat(self._camera, self._media_type)
            sdk.CameraSetTriggerMode(self._camera, 0)
            if self.exposure_us is not None:
                sdk.CameraSetAeState(self._camera, 0)
                sdk.CameraSetExposureTime(self._camera, self.exposure_us)
            self._buffer_size = (
                cap.sResolutionRange.iWidthMax
                * cap.sResolutionRange.iHeightMax
                * (1 if mono else 3)
            )
            self._buffer = sdk.CameraAlignMalloc(self._buffer_size, 16)
            if not self._buffer:
                raise MemoryError("SDK could not allocate image buffer")
            sdk.CameraPlay(self._camera)
            self._sequence = 0
            self._session_id = str(uuid4())
            self._origin_ns = monotonic_ns()
        except BaseException:
            self.close()
            raise

    def read(self):
        if self._camera is None or not self._buffer:
            raise RuntimeError("camera is not open")
        if self._max_frames > 0 and self._sequence >= self._max_frames:
            return FrameRead(ReadStatus.END)
        sdk = self.sdk
        try:
            raw, head = sdk.CameraGetImageBuffer(self._camera, self.timeout_ms)
        except sdk.CameraException as exc:
            if exc.error_code == sdk.CAMERA_STATUS_TIME_OUT:
                return FrameRead(ReadStatus.TIMEOUT)
            raise
        acquired_ns = monotonic_ns()
        try:
            # Reject unsafe dimensions before the SDK writes to our allocation.
            geometry = FrameGeometry(head.iWidth, head.iHeight, self._format)
            if geometry.byte_count > self._buffer_size:
                raise ValueError("camera frame exceeds allocated output buffer")
            sdk.CameraImageProcess(self._camera, raw, self._buffer, head)
            if head.uiMediaType != self._media_type or head.uBytes != geometry.byte_count:
                raise ValueError("SDK output is not the requested packed image format")
            # Official Windows demo specifies bottom-up BMP output from the SDK.
            if platform.system() == "Windows":
                sdk.CameraFlipFrameBuffer(self._buffer, head, 1)
            pixels = ctypes.string_at(self._buffer, geometry.byte_count)
        finally:
            sdk.CameraReleaseImageBuffer(self._camera, raw)
        stamp = FrameStamp(
            self._run_id,
            self._session_id,
            f"mindvision:{self.camera_index}",
            self._sequence,
            (acquired_ns - self._origin_ns) / 1e9,
            TimestampBasis.HOST_MONOTONIC,
            acquired_ns,
        )
        self._sequence += 1
        return FrameRead(ReadStatus.FRAME, FramePacket(stamp, geometry, pixels))

    def close(self):
        camera, buffer = self._camera, self._buffer
        self._camera = self._buffer = None
        try:
            if camera is not None:
                self.sdk.CameraUnInit(camera)
        finally:
            if buffer:
                self.sdk.CameraAlignFree(buffer)
