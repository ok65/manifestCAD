"""World-space CAD dimensions. OCCT handles projection, orbit and zoom."""
from ...model_3d.selection.measurements import dimension_path


class MeasurementOverlay:
    """Own non-pickable dimensions separately from the part and transient menu."""

    def __init__(self, context, view):
        self.context = context
        self.view = view
        self._items = []

    @property
    def active(self):
        return bool(self._items)

    def clear(self, *, redraw=True):
        for item in self._items:
            self.context.Remove(item, False)
        self._items.clear()
        if redraw:
            self.view.Redraw()

    def show(self, command, text, picks):
        from build123d import Compound, Edge, Plane, Solid, Vector
        from OCP.AIS import AIS_Shape
        from OCP.Graphic3d import Graphic3d_ZLayerId_Topmost
        from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB

        curve, guides, anchor = dimension_path(command, picks)
        # Size arrowheads once in model units. The entire dimension then moves
        # with the part, even when the user turns the endpoints away from the eye.
        width, height = self.view.Window().Size()
        pixel = self.view.Camera().Scale() / max(1, height)
        size = pixel * 12
        lines = list(guides)
        heads = []
        if curve is not None:
            lines.append(curve)
            size = min(size, curve.length * 0.22)
            if not curve.is_closed:
                for t, sign in ((0., 1), (1., -1)):
                    tip = curve.position_at(t)
                    inward = curve.tangent_at(t) * sign
                    heads.append(Solid.make_cone(0, size * 0.42, size,
                                                 Plane(origin=tip, z_dir=inward)))

        # Offset the label so the measured span is visible even on short edges.
        up = Vector(*self.view.Up())
        right = up.cross(Vector(*self.view.Proj()))
        left = self.view.Convert(*anchor)[0] > width * 0.67
        end = anchor + (up + right * (-1.5 if left else 1.5)) * (pixel * 32)
        lines.append(Edge.make_line(anchor, end))
        if not heads:
            # Area, closed loops and zero gaps use a single leader at the pick.
            heads.append(Solid.make_cone(0, size * 0.42, size,
                                         Plane(origin=anchor, z_dir=end - anchor)))

        ink = Quantity_Color(0.98, 0.20, 0.015, Quantity_TOC_RGB)
        wire = AIS_Shape(Compound(lines).wrapped)
        wire.SetColor(ink)
        wire.SetWidth(2.6)
        arrows = AIS_Shape(Compound(heads).wrapped)
        arrows.SetColor(ink)
        label = self._label(end, text, left)
        for item, mode in ((wire, 0), (arrows, 1), (label, 0)):
            # Exclude dimensions from Fit All, selection and body depth testing.
            item.SetInfiniteState(True)
            item.SetZLayer(Graphic3d_ZLayerId_Topmost)
            self.context.Display(item, mode, -1, False)
            self._items.append(item)
        self.view.Redraw()

    @staticmethod
    def _label(point, text, left):
        from OCP.AIS import AIS_TextLabel
        from OCP.Aspect import Aspect_TODT_SUBTITLE
        from OCP.Graphic3d import Graphic3d_HTA_LEFT, Graphic3d_HTA_RIGHT, Graphic3d_VTA_CENTER
        from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB
        from OCP.TCollection import TCollection_ExtendedString
        from OCP.gp import gp_Pnt

        label = AIS_TextLabel()
        label.SetText(TCollection_ExtendedString(f"  {text}  ", True))
        label.SetPosition(gp_Pnt(*point))
        label.SetHJustification(Graphic3d_HTA_RIGHT if left else Graphic3d_HTA_LEFT)
        label.SetVJustification(Graphic3d_VTA_CENTER)
        label.SetZoomable(False)
        label.SetHeight(15)
        label.SetFont("Segoe UI")
        label.SetDisplayType(Aspect_TODT_SUBTITLE)
        label.SetColor(Quantity_Color(1, 1, 1, Quantity_TOC_RGB))
        label.SetColorSubTitle(Quantity_Color(0.01, 0.04, 0.06, Quantity_TOC_RGB))
        return label
