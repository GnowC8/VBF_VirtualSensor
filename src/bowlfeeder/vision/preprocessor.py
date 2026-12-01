"""ROI crop preprocessor with explicit geometry transformation history."""

from bowlfeeder.core.models import FrameGeometry, FramePacket, PixelFormat


class RoiCropPreprocessor:
    """Crops packed BGR8/MONO8 frames to a rectangular region of interest."""

    def __init__(self, x_min: int, y_min: int, x_max: int, y_max: int) -> None:
        if any(type(v) is not int or v < 0 for v in (x_min, y_min, x_max, y_max)):
            raise ValueError("ROI coordinates must be nonnegative integers")
        if x_min >= x_max or y_min >= y_max:
            raise ValueError("ROI must have positive width and height")
        self._x_min = x_min
        self._y_min = y_min
        self._x_max = x_max
        self._y_max = y_max
        self._tag = f"crop:{x_min},{y_min},{x_max},{y_max}"

    def process(self, frame: FramePacket) -> FramePacket:
        geom = frame.geometry
        if self._x_max > geom.width or self._y_max > geom.height:
            raise ValueError(
                f"ROI ({self._x_min},{self._y_min},{self._x_max},{self._y_max}) "
                f"exceeds frame dimensions ({geom.width}x{geom.height})"
            )
        if (
            self._x_min == 0
            and self._y_min == 0
            and self._x_max == geom.width
            and self._y_max == geom.height
        ):
            return frame
        channels = 3 if geom.pixel_format is PixelFormat.BGR8 else 1
        stride = geom.width * channels
        col_start = self._x_min * channels
        col_end = self._x_max * channels
        data = frame.pixels
        rows = [
            data[y * stride + col_start : y * stride + col_end]
            for y in range(self._y_min, self._y_max)
        ]
        new_geom = FrameGeometry(
            self._x_max - self._x_min,
            self._y_max - self._y_min,
            geom.pixel_format,
            (*geom.transforms, self._tag),
        )
        return FramePacket(frame.stamp, new_geom, b"".join(rows))
