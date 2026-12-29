"""Windows viewport checks for probing geometry without disturbing selection."""
import sys
import unittest


@unittest.skipUnless(sys.platform == "win32", "requires the Windows viewport")
class ProbeTests(unittest.TestCase):
    def test_probe_surface_and_plane(self):
        import tkinter as tk
        from build123d import Box, Plane, Vector
        from OCP.V3d import V3d_Zpos
        from manifestcad.model_3d import BuildResult
        from manifestcad.ui.viewport.tk_viewport import TkViewport

        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.geometry("640x480")
        frame = TkViewport(root)
        frame.pack(fill="both", expand=True)
        root.update()
        view = frame.view
        view.SetProj(V3d_Zpos)
        self.assertIsNone(frame.probe(320, 240))
        frame.display(BuildResult(Box(10, 10, 8), "block", {}, {}))
        view.FitAll()
        x, y = view.Convert(2., -3., 4.)
        frame.detect_at(x, y, redraw=True)
        before = frame.selection
        self.assertIsNotNone(before.hovered)
        self.assertLess((frame.probe(x, y) - Vector(2, -3, 4)).length, 2*view.Convert(1))
        self.assertIsNone(frame.probe(*view.Convert(8., 0., 0.)))
        self.assertIsNone(frame.probe(x, y, plane=Plane.YZ))
        datum = Plane(origin=(0, 0, -12), z_dir=(1, 0, 1))
        point = frame.probe(x, y, plane=datum)
        self.assertLess((point - Vector(2, -3, -14)).length, 3*view.Convert(1))
        self.assertEqual(frame.selection, before)

        frame.display(BuildResult(Box(10, 10, 2), "block", {}, {}), fit=False)
        self.assertAlmostEqual(frame.probe(x, y).Z, 1)
