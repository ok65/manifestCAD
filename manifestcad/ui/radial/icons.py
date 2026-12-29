"""Line icons centred on radial menu commands."""

from manifestcad.ui.operations.icons import draw_icon as draw_operation_icon


def draw_icon(canvas, label, x, y, colour, scale):
    """Draw a command in a 22 by 22 design space around (x, y)."""
    width = max(1, round(1.5 * scale))

    def points(*coords):
        return [origin + offset * scale
                for origin, offset in zip((x, y) * (len(coords) // 2), coords)]

    def line(*coords, arrow="none"):
        canvas.create_line(*points(*coords), fill=colour, width=width,
                           capstyle="round", joinstyle="round", arrow=arrow,
                           arrowshape=(5 * scale, 6 * scale, 2 * scale))

    def circle(cx, cy, radius):
        canvas.create_oval(*points(cx - radius, cy - radius, cx + radius, cy + radius),
                           outline=colour, width=width)

    if label == "Shapes":
        line(-9, -8, 2, -8, 2, 3, -9, 3, -9, -8)
        circle(4, 4, 6)
    elif label == "Line":
        line(-8, 8, 8, -8)
        circle(-8, 8, 2)
        circle(8, -8, 2)
    elif label == "Fillet":
        line(-9, 9, -9, 1)
        canvas.create_arc(*points(-9, -9, 11, 11), start=90, extent=90,
                          style="arc", outline=colour, width=width)
        line(1, -9, 9, -9)
    elif label == "Arc":
        canvas.create_arc(*points(-10, -6, 10, 14), start=0, extent=180,
                          style="arc", outline=colour, width=width)
        for dx in (-9, 0, 9):
            circle(dx, 4, 1.5)
    elif label == "Square":
        canvas.create_rectangle(*points(-9, -9, 9, 9), outline=colour, width=width)
    elif label == "Rectangle":
        canvas.create_rectangle(*points(-10, -6, 10, 6), outline=colour, width=width)
    elif label == "Polygon":
        line(-10, 0, -5, -9, 5, -9, 10, 0, 5, 9, -5, 9, -10, 0)
    elif label == "Circle":
        circle(0, 0, 9)
        line(-2, 0, 2, 0)
        line(0, -2, 0, 2)
    elif label == "Centred":
        canvas.create_rectangle(*points(-9, -9, 9, 9), outline=colour, width=width)
        line(-2, 0, 2, 0)
        line(0, -2, 0, 2)
        line(2, -2, 8, -8, arrow="last")
    elif label == "Corner to corner":
        canvas.create_rectangle(*points(-8, -8, 8, 8), outline=colour, width=width)
        line(-8, 8, 8, -8, arrow="both")
    elif label == "Finish":
        line(-9, 0, -3, 7, 9, -7)
    elif label == "Coincident":
        circle(0, 0, 4)
        for side in (-1, 1):
            line(0, side * 4, 0, side * 10)
            line(side * 4, 0, side * 10, 0)
    elif label == "Offset":
        line(-10, 3, -3, -8, 8, -8)
        line(-5, 9, 2, -2, 10, -2)
        line(6, 9, 6, 0, arrow="last")
    elif label in ("Feature", "Extrude", "Cut"):
        draw_operation_icon(canvas, x, y, 22 * scale, label.lower(), colour)
        if label == "Feature":
            line(0, -3, 0, -12, arrow="last")
    elif label == "Sketch":
        draw_operation_icon(canvas, x, y, 22 * scale, "sketch", colour)
    elif label == "Camera":
        line(-10, -5, -5, -5, -3, -8, 3, -8, 5, -5, 10, -5, 10, 8, -10, 8, -10, -5)
        circle(0, 1, 4)
    elif label == "View":
        line(-10, 0, -5, -5, 0, -6, 5, -5, 10, 0, 5, 5, 0, 6, -5, 5, -10, 0)
        circle(0, 0, 3)
    elif label in ("Isometric", "View Shaded", "View Wireframe", "View Partial", "View Line"):
        kind = "part" if label == "View Shaded" else "box"
        draw_operation_icon(canvas, x, y, 22 * scale, kind, colour)
        if label in ("View Wireframe", "View Partial"):
            dash = (2, 2) if label == "View Partial" else ()
            for ex, ey in ((0, -10), (-9, 5), (9, 5)):
                canvas.create_line(*points(0, 0, ex, ey), fill=colour, width=width, dash=dash)
    elif label == "Measure":
        line(-9, -9, -9, 5, -6, 8, -6, -3, 9, -3, 9, -6, -6, -6, -6, -9, -9, -9)
        line(2, -9, 5, -9, 5, 5, 2, 8, 2, -9)
    elif label == "Select":
        dash = max(1, round(3 * scale))
        canvas.create_rectangle(*points(-9, -9, 9, 9), outline=colour,
                                width=width, dash=(dash, dash))
    elif label == "Pick":
        line(-7, -9, 8, 0, 1, 1, 6, 8, 2, 10, -2, 3, -7, 8, -7, -9)
    elif label == "Normal to":
        line(-9, 2, 5, 2, 9, 9, -5, 9, -9, 2)
        line(0, 5, 0, -10, arrow="last")
    elif label == "Fit":
        for i in (-9, 9):
            for j in (-9, 9):
                line(i, j / 3, i, j, i / 3, j)
    elif label == "Area":
        canvas.create_rectangle(*points(-9, -7, 9, 7), outline=colour, width=width)
        line(-9, 2, 0, -7)
        line(-7, 7, 7, -7)
        line(0, 7, 9, -2)
    elif label == "Length":
        line(-10, 4, 5, -9, 10, -4, -5, 9, -10, 4)
        for i in range(1, 5):
            line(-10 + i * 3, 4 - i * 2.6, -8 + i * 3, 6 - i * 2.6)
    elif label == "Radius":
        circle(0, 0, 9)
        line(0, 0, 7, -6, arrow="last")
    elif label == "Distance":
        for i in (-9, 9):
            line(i, -6, i, 6)
        line(-9, 0, 9, 0, arrow="both")
    elif label == "Angle":
        line(6, -8, -9, 7, 10, 7)
        canvas.create_arc(*points(-18, -2, 0, 16), start=0, extent=45,
                          style="arc", outline=colour, width=width)
    elif label == "Clear":
        line(-7, -7, 7, 7)
        line(-7, 7, 7, -7)
    elif label == "Tree":
        line(-7, -9, -7, 7, -2, 7)
        line(-7, -3, -2, -3)
        for row in (-3, 7):
            canvas.create_rectangle(*points(-2, row - 3, 8, row + 3),
                                    outline=colour, width=width)
