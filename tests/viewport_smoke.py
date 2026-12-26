"""Desktop-only Tk/OCCT check. Run with python -m unittest tests.viewport_smoke."""
import sys
import unittest


@unittest.skipUnless(sys.platform == "win32", "requires the Windows viewport")
class ViewportTests(unittest.TestCase):
    def test_camera_controls(self):
        from examples.viewer import create_window

        root, frame = create_window()
        self.addCleanup(root.destroy)
        root.update()
        view = frame.view

        def drag(button, dx, dy, modifier=""):
            x, y = frame.winfo_width() // 2, frame.winfo_height() // 2
            frame.event_generate(f"<{modifier}ButtonPress-{button}>", x=x, y=y)
            frame.event_generate(f"<{modifier}B{button}-Motion>", x=x + dx, y=y + dy)
            frame.event_generate(f"<ButtonRelease-{button}>", x=x + dx, y=y + dy)
            root.update()

        self.assertTrue(frame.winfo_ismapped())
        before = view.Proj()
        drag(1, 75, 40)
        self.assertNotEqual(view.Proj(), before)
        target = view.At()
        drag(2, 40, -20)
        self.assertNotEqual(view.At(), target)
        orientation = view.Proj()
        target = view.At()
        drag(1, 40, -20, modifier="Shift-")
        self.assertNotEqual(view.At(), target)
        self.assertEqual(view.Proj(), orientation)
        drag(1, 30, 10)
        self.assertNotEqual(view.Proj(), orientation)

        scale = view.Camera().Scale()
        frame.event_generate("<MouseWheel>", x=300, y=240, delta=120)
        root.update()
        self.assertLess(view.Camera().Scale(), scale)
        frame.event_generate("<MouseWheel>", x=300, y=240, delta=-120)
        root.update()
        self.assertAlmostEqual(view.Camera().Scale(), scale)

        root.geometry("620x460")
        root.update()
        self.assertEqual(view.Window().Size(), (frame.winfo_width(), frame.winfo_height()))

    def test_hover_and_pick_drilled_cube(self):
        from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_VERTEX
        from examples.viewer import create_window

        root, frame = create_window()
        self.addCleanup(root.destroy)
        root.update()
        view, context = frame.view, frame.context

        def click(x, y):
            frame.event_generate("<ButtonPress-1>", x=x, y=y)
            frame.event_generate("<ButtonRelease-1>", x=x, y=y)

        def pick(point, kind):
            x, y = view.Convert(*point)
            frame.event_generate("<Motion>", x=x, y=y)
            self.assertTrue(context.HasDetected(), point)
            hovered = context.DetectedOwner().Shape()
            self.assertEqual(hovered.ShapeType(), kind, point)
            click(x, y)
            self.assertEqual(context.NbSelected(), 1)
            context.InitSelected()
            self.assertTrue(context.SelectedShape().IsSame(hovered), point)
            return hovered

        # Look into the hole from each end so its seam and both endpoints are exposed.
        view.SetProj(-0.78, 0.35, 0.52)
        view.FitAll(0.15)
        pick((2, 2, 10), TopAbs_FACE)
        pick((0, 5, 10), TopAbs_EDGE)
        pick((0, 0, 10), TopAbs_VERTEX)
        pick((7, 5, 9), TopAbs_FACE)
        pick((7, 5, 10), TopAbs_EDGE)
        view.SetProj(-0.78, 0.35, -0.52)
        view.FitAll(0.15)
        rim = pick((7, 5, 0), TopAbs_EDGE)

        frame.event_generate("<ButtonPress-1>", x=400, y=300)
        frame.event_generate("<B1-Motion>", x=470, y=340)
        frame.event_generate("<ButtonRelease-1>", x=470, y=340)
        context.InitSelected()
        self.assertEqual(context.NbSelected(), 1)
        self.assertTrue(context.SelectedShape().IsSame(rim))
        frame.event_generate("<Motion>", x=5, y=5)
        self.assertFalse(context.HasDetected())
        click(5, 5)
        self.assertEqual(context.NbSelected(), 0)
