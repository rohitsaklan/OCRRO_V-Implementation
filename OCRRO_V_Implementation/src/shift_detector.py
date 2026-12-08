from collections import deque
from statistics import mean, pstdev

class RollingShiftDetector:
    """Simple latency-shift detector for prototyping; tune threshold on held-out workloads."""
    def __init__(self, baseline, window_size=10, z_threshold=3.0):
        if not baseline: raise ValueError("baseline observations required")
        self.mu = mean(baseline)
        self.sigma = pstdev(baseline) or 1e-9
        self.window = deque(maxlen=window_size)
        self.z_threshold = z_threshold

    def update(self, value):
        self.window.append(float(value))
        if len(self.window) < self.window.maxlen:
            return {"shift": False, "z_score": None}
        current = mean(self.window)
        z = (current-self.mu)/self.sigma
        return {"shift": abs(z) >= self.z_threshold, "z_score": z}
