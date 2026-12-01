"""Read an injected camera source; optionally display frames with OpenCV."""

import logging

from bowlfeeder.core.models import PixelFormat, ReadStatus


def preview(source, *, frames=0, headless=False, max_timeouts=5, logger=None):
    if frames < 0 or max_timeouts <= 0:
        raise ValueError("frames must be nonnegative and max_timeouts positive")
    logger = logger if logger is not None else logging.getLogger(__name__)
    cv2 = np = None
    if not headless:
        import cv2
        import numpy as np

    count = streak = timeouts = 0
    last = None
    title = "MindVision camera - Q / Esc to close"
    try:
        source.open()
        logger.info("camera_opened", extra={"fields": {"device": source.device_name}})
        if cv2 is not None:
            cv2.namedWindow(title, cv2.WINDOW_NORMAL)
        while frames == 0 or count < frames:
            result = source.read()
            if result.status is ReadStatus.END:
                break
            if result.status is ReadStatus.TIMEOUT:
                timeouts += 1
                streak += 1
                logger.warning(
                    "camera_timeout",
                    extra={"fields": {"timeouts": timeouts, "consecutive_timeouts": streak}},
                )
                if streak >= max_timeouts:
                    raise TimeoutError("Camera exceeded consecutive timeout limit")
            else:
                streak = 0
                packet = result.packet
                if packet is None:
                    raise ValueError("FRAME read has no packet")
                last = packet.geometry
                count += 1
                logger.info(
                    "camera_frame_received",
                    extra={
                        "fields": {
                            "frames": count,
                            "sequence": packet.stamp.sequence,
                            "width": last.width,
                            "height": last.height,
                            "pixel_format": last.pixel_format,
                        }
                    },
                )
                if cv2 is not None:
                    shape = (last.height, last.width)
                    if last.pixel_format is PixelFormat.BGR8:
                        shape += (3,)
                    image = np.frombuffer(packet.pixels, dtype=np.uint8).reshape(shape)
                    cv2.imshow(title, image)
            if cv2 is not None:
                if cv2.waitKey(1) & 0xFF in (ord("q"), ord("Q"), 27):
                    break
                if cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                    break
    finally:
        try:
            source.close()
        finally:
            if cv2 is not None:
                cv2.destroyAllWindows()
    logging.getLogger(__name__).debug("Camera preview finished")
    return {
        "mode": "mindvision_camera",
        "frames": count,
        "timeouts": timeouts,
        "width": last.width if last else None,
        "height": last.height if last else None,
        "pixel_format": last.pixel_format if last else None,
        "timestamp_basis": "host_monotonic",
    }
