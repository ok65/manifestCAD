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
