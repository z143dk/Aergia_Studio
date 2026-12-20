"""
TSX Assist — Local-first, warnings-only driver assistance vision engine.

SAFETY BOUNDARY:
    Advisory warnings ONLY. Never steers, brakes, or controls throttle.
    Zero vehicle-control code exists anywhere in this package.
"""

SAFETY_MODE = "WARNINGS_ONLY_ADVISORY"
VEHICLE_CONTROL_CAPABLE = False

__all__ = ["SAFETY_MODE", "VEHICLE_CONTROL_CAPABLE"]
