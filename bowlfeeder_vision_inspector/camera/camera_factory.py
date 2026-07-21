from typing import Any

from bowlfeeder_vision_inspector.camera.camera_interface import CameraInterface
from bowlfeeder_vision_inspector.camera.mindvision_camera import MindVisionCamera
from bowlfeeder_vision_inspector.camera.mock_camera import MockCamera


def create_camera(camera_config: dict[str, Any]) -> CameraInterface:
    source = camera_config["source"]
    if source == "mock":
        return MockCamera(resolution=tuple(camera_config.get("resolution", (1280, 720))))
    return MindVisionCamera(device_index=source)
