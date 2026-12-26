"""Small CAD glyphs drawn in the tree's own coordinate space."""


def draw_icon(canvas, x, y, size, kind, colour):
    """Draw a wire box, a drilled block or a 2D profile centred on (x, y)."""
    def points(*coords):
        return [origin + value * size / 20 for origin, value in zip((x, y) * (len(coords) // 2), coords)]

    width = max(1, round(size / 16))
    if kind == "sketch":
        canvas.create_rectangle(*points(-8, -7, 6, 7), outline=colour, width=width)
        canvas.create_oval(*points(-5, -4, 3, 4), outline=colour, width=width)
        return

    canvas.create_polygon(*points(0, -9, 8, -5, 8, 5, 0, 9, -8, 5, -8, -5),
                          fill="", outline=colour, width=width)
    canvas.create_line(*points(-8, -5, 0, 0, 8, -5), fill=colour, width=width)
    canvas.create_line(*points(0, 0, 0, 9), fill=colour, width=width)
    if kind == "cut":
        canvas.create_oval(*points(-3, -6, 3, -3), outline=colour, width=width)
    elif kind == "part":
        canvas.create_polygon(*points(-7, -4, -1, 0, -1, 7, -7, 4), fill=colour)
