"""Capture live MindVision video through the official SDK.

Run: .venv/Scripts/python.exe capture.py
Press Q or Esc, or close the video window, to stop.
"""

import argparse
import sys
from pathlib import Path

from bowlfeeder.acquisition.mindvision import MindVisionSource, load_sdk
from bowlfeeder.core.models import PixelFormat, ReadStatus


def main():
    parser = argparse.ArgumentParser(description="Capture live video from a MindVision camera")
    parser.add_argument(
        "--sdk-path", type=Path,
        default=Path(__file__).resolve().parent.parent / "mindvision/Python/mvsdk.py",
    )
    parser.add_argument("--dll-dir", type=Path)
    parser.add_argument("--camera-index", type=int, default=0)
    parser.add_argument("--exposure-us", type=float)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--frames", type=int, default=0, help="0 captures continuously")
    args = parser.parse_args()
    if args.frames < 0:
        parser.error("--frames must be nonnegative")

    source = cv2 = None
    count = timeouts = 0
    title = "MindVision live capture - Q / Esc to exit"
    try:
        if not args.headless:
            import cv2
            import numpy as np

        sdk = load_sdk(args.sdk_path, args.dll_dir)
        source = MindVisionSource(
            sdk, camera_index=args.camera_index, exposure_us=args.exposure_us,
        )
        source.open()
        print(f"Camera opened: {source.device_name}", flush=True)
        if cv2 is not None:
            cv2.namedWindow(title, cv2.WINDOW_NORMAL)

        while args.frames == 0 or count < args.frames:
            # CameraGetImageBuffer / CameraImageProcess in the SDK adapter.
            result = source.read()
            if result.status is ReadStatus.END:
                break
            if result.status is ReadStatus.TIMEOUT:
                timeouts += 1
                print(f"Camera timeout: {timeouts}/5 consecutive", flush=True)
                if timeouts >= 5:
                    raise TimeoutError("No frames received for 5 consecutive reads")
            else:
                timeouts = 0
                packet = result.packet
                geometry = packet.geometry
                count += 1
                print(
                    f"Frame {count}: {geometry.width}x{geometry.height} "
                    f"{geometry.pixel_format} sequence={packet.stamp.sequence}",
                    flush=True,
                )
                if cv2 is not None:
                    shape = (geometry.height, geometry.width)
                    if geometry.pixel_format is PixelFormat.BGR8:
                        shape += (3,)
                    frame = np.frombuffer(packet.pixels, dtype=np.uint8).reshape(shape)
                    # `frame` is the captured image; add image processing here.
                    cv2.imshow(title, frame)

            if cv2 is not None:
                if cv2.waitKey(1) & 0xFF in (ord("q"), ord("Q"), 27):
                    break
                if cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                    break
    except KeyboardInterrupt:
        return 0
    except Exception as exc:
        print(f"Capture failed: {exc}", file=sys.stderr, flush=True)
        return 1
    finally:
        try:
            if source is not None:
                source.close()
        finally:
            if cv2 is not None:
                cv2.destroyAllWindows()
            print(f"Capture stopped. Frames received: {count}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
