"""Direct MindVision SDK acquisition; OpenCV is not used to acquire images."""

import ctypes
import importlib.util
import ipaddress
import os
import platform
import subprocess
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


def discover_cameras(sdk):
    """Enumerate without opening; require ICMP response for network devices."""
    result = []
    for index, device in enumerate(sdk.CameraEnumerateDevice()):
        port = device.GetPortType()
        item = dict(
            index=index,
            name=device.GetFriendlyName(),
            serial=device.GetSn(),
            port=port,
            ip=None,
            reachable=False,
            error=None,
        )
        try:
            if "NET" in port.upper() or "GIGE" in port.upper():
                network = sdk.CameraGigeGetIp(device)
                address = str(ipaddress.IPv4Address(network[0]))
                if len(network) >= 3:
                    item["subnet_mask"], item["gateway"] = network[1:3]
                item["ip"] = address
                args = (
                    ["ping", "-n", "1", "-w", "1000", address]
                    if os.name == "nt"
                    else ["ping", "-c", "1", "-W", "1", address]
                )
                item["reachable"] = (
                    subprocess.run(
                        args,
                        capture_output=True,
                        timeout=3,
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                    ).returncode
                    == 0
                )
                if not item["reachable"]:
                    item["error"] = "Camera không phản hồi ping"
            else:
                item["reachable"] = True
        except Exception as exc:
            item["error"] = str(exc)
        for key, getter in (
            ("model", "GetProductName"),
            ("product_series", "GetProductSeries"),
            ("sensor_type", "GetSensorType"),
            ("driver_version", "GetDriverVersion"),
        ):
            try:
                item[key] = getattr(device, getter)()
            except AttributeError:
                item[key] = "N/A"
        result.append(item)
    return result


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
        self._isp_transforms = ()

    def connect(self):
        if self._camera is not None:
            raise RuntimeError("camera is already open")
        sdk = self.sdk
        devices = sdk.CameraEnumerateDevice()
        if not devices:
            raise RuntimeError("No MindVision camera found. Check cable, power and driver.")
        if self.camera_index >= len(devices):
            raise ValueError(f"camera_index out of range; found {len(devices)} camera(s)")
        device = devices[self.camera_index]
        self.product_name = device.GetProductName() if hasattr(device, "GetProductName") else "N/A"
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
            self._sequence = 0
            self._session_id = str(uuid4())
            self._origin_ns = monotonic_ns()
        except BaseException:
            self.close()
            raise

    def open(self):
        if self._camera is None:
            self.connect()
        transforms = []
        for key, getter in (
            ("rotate_ccw_quarter_turns", "CameraGetRotate"),
            ("monochrome", "CameraGetMonochrome"),
            ("gamma", "CameraGetGamma"),
            ("contrast", "CameraGetContrast"),
            ("saturation", "CameraGetSaturation"),
        ):
            try:
                transforms.append(f"mindvision_isp_{key}={getattr(self.sdk, getter)(self._camera)}")
            except (AttributeError, self.sdk.CameraException):
                pass
        for direction in (0, 1):
            try:
                mirror = self.sdk.CameraGetMirror(self._camera, direction)
                transforms.append(f"mindvision_isp_mirror_{direction}={mirror}")
            except (AttributeError, self.sdk.CameraException):
                pass
        self._isp_transforms = tuple(transforms)
        self.sdk.CameraPlay(self._camera)
        self._sequence = 0
        self._session_id = str(uuid4())
        self._origin_ns = monotonic_ns()

    def pause_acquisition(self):
        if self._camera is not None:
            self.sdk.CameraPause(self._camera)

    def settings(self):
        if self._camera is None:
            raise RuntimeError("Camera is not connected")
        sdk, handle = self.sdk, self._camera
        cap = sdk.CameraGetCapability(handle)
        result = {}
        for name, getter, unit in (
            ("exposure_us", "CameraGetExposureTime", "us"),
            ("auto_exposure", "CameraGetAeState", "boolean"),
            ("gain", "CameraGetAnalogGain", "SDK gain index"),
            ("frame_speed", "CameraGetFrameSpeed", "SDK speed index"),
            ("trigger", "CameraGetTriggerMode", "SDK mode index"),
            ("rotation", "CameraGetRotate", "CCW quarter-turns"),
            ("monochrome", "CameraGetMonochrome", "boolean"),
            ("gamma", "CameraGetGamma", "SDK gamma"),
            ("contrast", "CameraGetContrast", "SDK contrast"),
            ("saturation", "CameraGetSaturation", "SDK saturation"),
        ):
            try:
                result[name] = {
                    "value": getattr(sdk, getter)(handle),
                    "unit": unit,
                    "supported": True,
                }
            except Exception:
                result[name] = {"value": None, "unit": unit, "supported": False}
        try:
            lo, hi, step = sdk.CameraGetExposureTimeRange(handle)
            result["exposure_us"].update(min=lo, max=hi, step=step)
        except Exception:
            result["exposure_us"]["supported"] = False
        result["gain"].update(
            min=cap.sExposeDesc.uiAnalogGainMin, max=cap.sExposeDesc.uiAnalogGainMax, step=1
        )
        result["frame_speed"].update(min=0, max=cap.iFrameSpeedDesc - 1, step=1)
        result["trigger"].update(min=0, max=cap.iTriggerDesc - 1, step=1)
        result["rotation"].update(
            min=0,
            max=3,
            step=1,
            choices=[{"value": i, "label": f"{i * 90} degrees CCW"} for i in range(4)],
        )
        for key, field in (
            ("gamma", "sGammaRange"),
            ("contrast", "sContrastRange"),
            ("saturation", "sSaturationRange"),
        ):
            limits = getattr(cap, field, None)
            if limits is None or limits.iMax < limits.iMin:
                result[key]["supported"] = False
            else:
                result[key].update(min=limits.iMin, max=limits.iMax, step=1)
        for key, direction in (("mirror_horizontal", 0), ("mirror_vertical", 1)):
            try:
                result[key] = {
                    "value": sdk.CameraGetMirror(handle, direction),
                    "supported": True,
                    "unit": "boolean",
                    "min": 0,
                    "max": 1,
                    "step": 1,
                }
            except Exception:
                result[key] = {"value": None, "supported": False, "unit": "unsupported"}
        resolution = sdk.CameraGetImageResolution(handle)
        result["width"] = {"value": resolution.iWidth, "supported": False, "unit": "px (read-only)"}
        result["height"] = {
            "value": resolution.iHeight,
            "supported": False,
            "unit": "px (read-only)",
        }
        result["pixel_format"] = {
            "value": self._format.value,
            "supported": False,
            "unit": "SDK output",
        }
        result["resolution_preset"] = {
            "value": resolution.iIndex,
            "unit": "SDK preset",
            "supported": cap.iImageSizeDesc > 0,
            "choices": [
                {
                    "value": cap.pImageSizeDesc[i].iIndex,
                    "label": f"{cap.pImageSizeDesc[i].iWidth} x {cap.pImageSizeDesc[i].iHeight}",
                }
                for i in range(cap.iImageSizeDesc)
            ],
        }
        result["pixel_format"].update(
            supported=True,
            choices=[{"value": "mono8", "label": "MONO8"}]
            + ([] if cap.sIspCapacity.bMonoSensor else [{"value": "bgr8", "label": "BGR8"}]),
        )
        for key, array, count in (
            ("trigger", cap.pTriggerDesc, cap.iTriggerDesc),
            ("frame_speed", cap.pFrameSpeedDesc, cap.iFrameSpeedDesc),
        ):
            result[key]["choices"] = [
                {"value": array[i].iIndex, "label": array[i].GetDescription()} for i in range(count)
            ]
        result["auto_gain"] = {
            "value": None,
            "supported": False,
            "unit": "not separately exposed by binding",
        }
        return result

    def apply_settings(self, values):
        settings = self.settings()
        values = dict(values)
        special = {}
        for key in ("resolution_preset", "pixel_format"):
            if key in values:
                value = values.pop(key)
                if value not in [x["value"] for x in settings[key]["choices"]]:
                    raise ValueError(f"Unsupported {key}")
                special[key] = value
        setters = {
            "exposure_us": "CameraSetExposureTime",
            "auto_exposure": "CameraSetAeState",
            "gain": "CameraSetAnalogGain",
            "frame_speed": "CameraSetFrameSpeed",
            "trigger": "CameraSetTriggerMode",
            "rotation": "CameraSetRotate",
            "monochrome": "CameraSetMonochrome",
            "gamma": "CameraSetGamma",
            "contrast": "CameraSetContrast",
            "saturation": "CameraSetSaturation",
            "mirror_horizontal": "CameraSetMirror",
            "mirror_vertical": "CameraSetMirror",
        }
        for key, value in values.items():
            item = settings.get(key, {})
            if key not in setters or not item.get("supported"):
                raise ValueError(f"Unsupported parameter: {key}")
            if type(value) not in (int, float) or not float("-inf") < value < float("inf"):
                raise ValueError(f"Invalid parameter: {key}")
            if value < item.get("min", 0) or value > item.get("max", 1):
                raise ValueError(f"Out of range: {key}")
            if key != "exposure_us" and value != int(value):
                raise ValueError(f"Expected integer: {key}")
        for key, value in values.items():
            if key in ("mirror_horizontal", "mirror_vertical"):
                self.sdk.CameraSetMirror(
                    self._camera, 0 if key == "mirror_horizontal" else 1, int(value)
                )
                continue
            getattr(self.sdk, setters[key])(
                self._camera, value if key == "exposure_us" else int(value)
            )
        if "resolution_preset" in special:
            cap = self.sdk.CameraGetCapability(self._camera)
            preset = next(
                cap.pImageSizeDesc[i]
                for i in range(cap.iImageSizeDesc)
                if cap.pImageSizeDesc[i].iIndex == special["resolution_preset"]
            )
            self.sdk.CameraSetImageResolution(self._camera, preset)
        if "pixel_format" in special:
            fmt = PixelFormat(special["pixel_format"])
            media = (
                self.sdk.CAMERA_MEDIA_TYPE_MONO8
                if fmt == PixelFormat.MONO8
                else self.sdk.CAMERA_MEDIA_TYPE_BGR8
            )
            self.sdk.CameraSetIspOutFormat(self._camera, media)
            self._format, self._media_type = fmt, media
        return self.settings()

    def metadata(self):
        result = {
            "device_name": self.device_name,
            "manufacturer": "N/A",
            "model": getattr(self, "product_name", "N/A"),
            "sensor": self._format.value,
            "firmware": "N/A",
        }
        try:
            result["firmware"] = self.sdk.CameraGetFirmwareVersion(self._camera)
        except Exception:
            pass
        return result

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
            geometry = FrameGeometry(head.iWidth, head.iHeight, self._format, self._isp_transforms)
            if geometry.byte_count > self._buffer_size:
                raise ValueError("camera frame exceeds allocated output buffer")
            sdk.CameraImageProcess(self._camera, raw, self._buffer, head)
            geometry = FrameGeometry(head.iWidth, head.iHeight, self._format, self._isp_transforms)
            if geometry.byte_count > self._buffer_size:
                raise ValueError("SDK processed frame exceeds allocated output buffer")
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
