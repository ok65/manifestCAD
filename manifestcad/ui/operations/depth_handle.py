"""Map a sketch-normal distance to a draggable arrow in an orthographic view."""
from dataclasses import dataclass
from math import copysign, hypot


@dataclass(frozen=True)
class DepthHandle:
    start: tuple[float, float]
    tip: tuple[float, float]
    axis: tuple[float, float]
    pixels_per_unit: float
    radius: float

    def hit(self, x, y):
        """Include the arrowhead and a little space either side of the shaft."""
        dx, dy = x - self.start[0], y - self.start[1]
        vx, vy = self.tip[0] - self.start[0], self.tip[1] - self.start[1]
        t = (dx * vx + dy * vy) / (vx * vx + vy * vy)
        t = min(1, max(0, t))
        return hypot(dx - t * vx, dy - t * vy) <= self.radius

    def dragged_depth(self, initial_signed_depth, dx, dy):
        """Project the full gesture onto the axis frozen at button press."""
        ux, uy = self.axis
        return initial_signed_depth + (dx * ux + dy * uy) / self.pixels_per_unit


def project_handle(view, centre, normal, signed_depth, scale):
    from build123d import Vector

    start = view.Convert(*centre)
    camera = view.Camera()
    up = Vector(camera.OrthogonalizedUp())
    right = up.cross(Vector(*view.Proj()))
    x, y = normal.dot(right), -normal.dot(up)
    projected = hypot(x, y)
    if projected < 0.1:
        # Looking down the axis: use a vertical slider instead of amplifying jitter.
        x, y = 0.0, -copysign(1, normal.dot(Vector(*view.Proj())))
        projected = 1.0
    axis = x / projected, y / projected
    width, height = view.Window().Size()
    pixels = projected * max(1, height) / camera.Scale()
    # Leave the tip reachable even for a sweep extending far beyond the screen.
    # Only the control is clipped. Dragging still uses the true model distance.
    minimum = 48 * scale
    length = max(abs(signed_depth) * pixels, minimum)
    for origin, unit, limit in zip(start, axis, (width, height)):
        if abs(unit) > 1e-6:
            edge = limit - 16 * scale if unit * signed_depth > 0 else 16 * scale
            length = min(length, max(minimum, abs(edge - origin) / abs(unit)))
    length = copysign(length, signed_depth)
    tip = start[0] + axis[0] * length, start[1] + axis[1] * length
    return DepthHandle(start, tip, axis, pixels, 12 * scale)
