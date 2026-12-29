"""Small CAD glyphs drawn in the tree's own coordinate space."""


def draw_icon(canvas, x, y, size, kind, colour):
    """Draw each operation in a single ink, including the marking menu variants."""
    def points(*coords):
        return [origin + value * size / 20 for origin, value in zip((x, y) * (len(coords) // 2), coords)]

    def line(*coords):
        canvas.create_line(*points(*coords), fill=colour, width=max(1, size / 15),
                           capstyle="round", joinstyle="round")

    if kind == "extrude":
        line(-9, 0, 0, 4, 9, 0, 9, 5, 0, 9, -9, 5, -9, 0, -4, -2)
        line(4, -2, 9, 0)
        line(0, 4, 0, 9)
        line(0, 0, 0, -9)
        line(-4, -5, 0, -9, 4, -5)
    elif kind == "cut":
        line(-9, -2, -5, -2, -5, 4, 5, 4, 5, -2, 9, -2, 9, 8, -9, 8, -9, -2)
        line(0, -9, 0, 0)
        line(-3, -3, 0, 0, 3, -3)
    elif kind == "sketch":
        line(-8, 6, -8, -7, 3, -7, -8, 6)
        for px, py in ((-8, 6), (-8, -7), (3, -7)):
            canvas.create_rectangle(*points(px - 1.2, py - 1.2, px + 1.2, py + 1.2), fill=colour, outline="")
        line(-3, 9, -2, 5, 7, -4, 10, -1, 1, 8, -3, 9)
        line(5, -2, 8, 1)
    else:
        line(0, -9, 8, -5, 8, 5, 0, 9, -8, 5, -8, -5, 0, -9)
        line(-8, -5, 0, 0, 8, -5)
        line(0, 0, 0, 9)
