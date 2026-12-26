"""Create the first body and expose its original top plane."""


def make_box(parameters):
    from build123d import Align, Box, Plane, Pos

    w, l, h = parameters["dimensions"]
    x, y, z = parameters.get("position", [0, 0, 0])
    if min(w, l, h) <= 0:
        raise ValueError("Box dimensions must be positive")
    solid = Pos(x, y, z) * Box(w, l, h, align=(Align.MIN,) * 3)
    return solid, Plane(origin=(x, y, z + h))
