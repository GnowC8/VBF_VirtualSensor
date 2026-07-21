"""Constant-velocity Kalman filter, state [x, y, vx, vy].

Q (process noise) and R (measurement noise) come from
config: tracking.kalman.process_noise_q / measurement_noise_r — never
hardcoded. Returns both the smoothed position and the estimated velocity,
which `core/counter.py` uses to compute nozzle-fire timing (t_ETA).

TODO: implement using filterpy.kalman.KalmanFilter (see requirements.txt).
"""
from __future__ import annotations

import numpy as np


class ConstantVelocityKalmanFilter:
    def __init__(self, process_noise_q: float, measurement_noise_r: float) -> None:
        self._q = process_noise_q
        self._r = measurement_noise_r
        raise NotImplementedError("TODO: initialize filterpy KalmanFilter state [x, y, vx, vy]")

    def predict(self) -> np.ndarray:
        """Advance the state one time step. Returns predicted [x, y, vx, vy]."""
        raise NotImplementedError("TODO: implement predict step")

    def update(self, measurement: tuple[float, float]) -> np.ndarray:
        """Incorporate a new (x, y) measurement. Returns corrected [x, y, vx, vy]."""
        raise NotImplementedError("TODO: implement update step")
