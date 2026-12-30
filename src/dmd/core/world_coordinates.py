"""Shared conservative authoring-coordinate policy for idTech4 content."""

DMD_WORLD_COORDINATE_LIMIT = 65536.0
DMD_MIN_SCALE = 0.1


def normalize_degrees(value):
    return float(value) % 360.0


def scale_delta_to_factor(percent):
    """Map UI delta percent to a positive factor; -100% deliberately means 0.1x."""
    value=max(-100.0,float(percent))
    if value<=-100.0:return DMD_MIN_SCALE
    return 1.0+value/100.0 if value>=0 else 1.0+0.9*value/100.0


def scale_factor_to_delta(factor):
    value=max(DMD_MIN_SCALE,float(factor))
    return (value-1.0)*100.0 if value>=1 else (value-1.0)*100.0/0.9


def require_world_points(points):
    if any(abs(float(value))>DMD_WORLD_COORDINATE_LIMIT for point in points for value in point):raise ValueError("WORLD_COORDINATE_LIMIT_EXCEEDED")
