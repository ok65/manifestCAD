"""Desktop-only Tk/OCCT check. Run with python -m unittest tests.viewport_smoke."""
import sys
import time
import unittest


@unittest.skipUnless(sys.platform == "win32", "requires the Windows viewport")
class ViewportTests(unittest.TestCase):
    def wait_for_camera(self, root, frame, sample=None):
        deadline = time.monotonic() + 5
        samples = set()
        root.update()
        while frame.camera.moving:
            if time.monotonic() >= deadline:
                self.fail("Camera animation did not finish")
            if sample:
                samples.add(sample())
            root.update()
            time.sleep(0.003)
        return samples

    def test_file_menu_creates_and_opens_models_in_place(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from app import create_window
        from manifestcad.parametric_model import ParametricModel

        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "New bracket.json"
        original = Path(__file__).resolve().parents[1] / "examples" / "l_bracket.json"
        root, frame = create_window(original)
        self.addCleanup(root.destroy)
        root.update()
        files = root.file_menu
        self.assertTrue(files.master.winfo_ismapped())
        with patch("tkinter.filedialog.asksaveasfilename", return_value=str(path)):
            files.invoke(0)
        root.update()
        self.assertEqual(root.session.path, path.resolve())
        self.assertEqual(ParametricModel.load(path).operations, [])
        self.assertIn(path.stem, root.title())
        self.assertFalse(frame.has_solid)
        self.assertTrue(root.start_panel.winfo_ismapped())
        xy = next(w for w in root.start_panel.winfo_children() if w.cget("text") == "XY")
        xy.invoke()
        root.update()
        self.assertTrue(root.sketch.active)
        self.assertFalse(root.start_panel.winfo_ismapped())
        sketch = root.sketch.operation_id
        root.session.add_circle(sketch, (0, 0), 4)
        saved = path.read_bytes()
        with patch("tkinter.filedialog.askopenfilename", return_value=""):
            files.invoke(1)
        self.assertTrue(root.sketch.active)
        broken = path.with_name("broken.json")
        broken.write_text("{")
        with patch("tkinter.messagebox.showerror") as error:
            root._switch_model(broken)
            root._switch_model(path, create=True)
            self.assertEqual(error.call_count, 2)
        self.assertEqual(root.session.path, path.resolve())
        self.assertTrue(root.sketch.active)
        frame.focus_force()
        root.update()
        # Ctrl+N must reach File even while sketch mode intercepts the N shortcut.
        self.wait_for_camera(root, frame)
        root.sketch._set_tool("circle")
        frame.event_generate("<ButtonPress-1>", x=400, y=310)
        frame.event_generate("<ButtonRelease-1>", x=400, y=310)
        other = path.with_name("cancelled.json")
        with patch("tkinter.filedialog.asksaveasfilename", return_value=str(other)), \
                patch("tkinter.messagebox.askokcancel", return_value=False) as confirm:
            frame.event_generate("<Control-n>")
            root.update()
            confirm.assert_called_once()
        self.assertFalse(other.exists())
        self.assertTrue(root.sketch.has_draft)
        frame.event_generate("<Escape>")
        root.update()
        with patch("tkinter.filedialog.askopenfilename", return_value=str(original)):
            frame.event_generate("<Control-o>")
            root.update()
        self.assertFalse(root.sketch.active)
        self.assertTrue(frame.has_solid)
        self.assertEqual(root.session.path, original)
        self.assertIsNone(root.operation_tree.selected_id)
        with patch("tkinter.filedialog.askopenfilename", return_value=str(path)):
            files.invoke(1)
        root.update()
        self.assertIn(sketch, root.session.available_profiles)
        self.assertEqual(saved, path.read_bytes())
        root._create_feature(sketch, "add")
        with patch("tkinter.messagebox.askokcancel", return_value=False):
            root._switch_model(original)
        self.assertTrue(root.feature.active)
        root.feature.apply()
        root.update()
        self.assertTrue(frame.has_solid)
        self.assertEqual(ParametricModel.load(path).operation_count, 2)

    def test_feature_menu_from_outline_selection_and_tree(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from app import create_window
        from manifestcad.model_3d.sketches.placement import coincident_plane

        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "part.json"
        example = Path(__file__).resolve().parents[1] / "examples" / "l_bracket.json"
        path.write_bytes(example.read_bytes())
        root, frame = create_window(path)
        self.addCleanup(root.destroy)
        root.update()
        session = root.session
        top = next(face for face in session.result.solid.faces()
                   if face.is_planar and face.normal_at().Z > 0.99 and abs(face.center().Z - 6) < 1e-6)
        key = session.create_sketch(coincident_plane(session.result.solid_id, top))
        session.add_circle(key, (40, 20), 4)
        root._refresh()
        root.update()
        menu = frame.menu
        x, y = frame.view.Convert(44., 20., 6.)
        frame.event_generate("<ButtonPress-3>", x=x, y=y)
        self.assertIn("Feature", menu._groups)
        self.assertEqual(frame.selection.hovered_profile, key)
        frame.event_generate("<ButtonRelease-3>", x=x, y=y)
        frame.event_generate("<ButtonPress-1>", x=x, y=y)
        frame.event_generate("<ButtonRelease-1>", x=x, y=y)
        self.assertEqual(frame.selection.selected_profile, key)
        frame.event_generate("<ButtonPress-3>", x=700, y=400)
        self.assertIn("Feature", menu._groups)
        frame.event_generate("<ButtonRelease-3>", x=700, y=400)

        tree = root.operation_tree
        frame.select_owner(None)
        row = tree.winfo_height() - tree._step // 2
        tree.event_generate("<ButtonPress-1>", x=50, y=row)
        tree.event_generate("<ButtonRelease-1>", x=50, y=row)
        self.assertEqual(frame.selection.selected_profile, key)
        frame.event_generate("<ButtonPress-3>", x=700, y=400)
        self.assertIn("Feature", menu._groups)
        frame.event_generate("<ButtonRelease-3>", x=700, y=400)
        frame.select_owner(None)
        self.assertIsNone(tree.selected_id)
        tree.event_generate("<ButtonPress-3>", x=50, y=row)
        self.assertIn("Feature", menu._groups)
        tree.event_generate("<ButtonRelease-3>", x=menu._x - tree.winfo_x() + round(55 * menu._scale),
                            y=menu._y - tree.winfo_y() - round(135 * menu._scale))
        root.update()
        tool = root.feature
        self.assertTrue(tool.active)
        self.assertEqual(tool.signed_depth, -10)
        saved = path.read_bytes()
        top_id = session.result.solid_id
        self.assertTrue(tool.bar.winfo_ismapped())
        self.assertEqual(root.winfo_containing(tool.entry.winfo_rootx() + 6,
                                              tool.entry.winfo_rooty() + 6), tool.entry)

        def preview_volume():
            from build123d import Compound
            deadline = time.monotonic() + 3
            while tool._job is not None and time.monotonic() < deadline:
                root.update()
                time.sleep(0.003)
            self.assertIsNone(tool._job)
            self.assertIsNotNone(tool.preview._shape, tool.error.get())
            return Compound.cast(tool.preview._shape.Shape()).volume

        # Park the controls clear of the sketch. Depth changes must leave them there.
        tool.title.event_generate("<ButtonPress-1>", x=5, y=5)
        dx = 100 - tool.bar.winfo_x()
        dy = 150 - tool.bar.winfo_y()
        tool.title.event_generate("<B1-Motion>", x=5 + dx, y=5 + dy)
        tool.title.event_generate("<ButtonRelease-1>", x=5 + dx, y=5 + dy)
        root.update()
        self.assertEqual((tool.bar.winfo_x(), tool.bar.winfo_y()), (100, 150))
        for mode, sign in (("subtract", -1), ("add", 1)):
            if mode == "add":
                from OCP.V3d import V3d_Zpos
                root._create_feature(key, mode)
                frame.camera.snap_to(V3d_Zpos)
                self.wait_for_camera(root, frame)
                self.assertAlmostEqual(tool.handle.axis[0], 0)
                self.assertEqual(tool.handle.start, frame.view.Convert(40., 20., 6.))
                root.update()
            frame.focus_force()
            root.update()
            tool.entry.selection_clear()
            for gesture in ("<ButtonPress-1>", "<ButtonRelease-1>"):
                tool.entry.event_generate(gesture, x=tool.entry.winfo_width() - 9, y=8)
            root.update()
            self.assertEqual(tool.entry.index("sel.first"), 0)
            self.assertEqual(tool.entry.index("sel.last"), tool.entry.index("end"))
            for key_name in ("4", "period", "5"):
                tool.entry.event_generate("<KeyPress>", keysym=key_name)
            self.assertEqual(tool.depth.get(), "4.5")
            self.assertEqual(tool.signed_depth, sign * 4.5)
            initial_volume = preview_volume()
            handle = tool.handle
            px, py = map(round, handle.tip)
            frame.event_generate("<ButtonPress-1>", x=px, y=py)
            dx, dy = (round(sign * 3 * handle.pixels_per_unit * v) for v in handle.axis)
            frame.event_generate("<B1-Motion>", x=px+dx, y=py+dy)
            frame.event_generate("<ButtonRelease-1>", x=px+dx, y=py+dy)
            root.update()
            self.assertAlmostEqual(float(tool.depth.get()), 7.5, delta=1 / handle.pixels_per_unit)
            expected = 6 if mode == "subtract" else float(tool.depth.get())
            self.assertAlmostEqual(preview_volume() / initial_volume, expected / 4.5)
            if mode == "subtract":
                self.assertEqual((tool.bar.winfo_x(), tool.bar.winfo_y()), (100, 150))
            self.assertEqual(path.read_bytes(), saved)
            self.assertEqual(session.result.solid_id, top_id)
            tool.flip()
            self.assertEqual(tool.sign, -sign)
            frame.focus_force()
            root.update()
            frame.event_generate("<Escape>")
            root.update()
            self.assertEqual(path.read_bytes(), saved)
            self.assertFalse(tool.bar.winfo_ismapped())

        root._create_feature(key, "subtract")
        tool.depth.set("0")
        tool.apply()
        self.assertTrue(tool.active)
        self.assertEqual(path.read_bytes(), saved)
        tool.depth.set("3.25")
        tool.entry.focus_force()
        root.update()
        tool.entry.event_generate("<Return>")
        root.update()
        self.assertFalse(tool.active, tool.error.get())
        self.assertEqual(session.model.operations[-1]["parameters"]["depth"], 3.25)
        self.assertEqual(session.model.operations[-1]["parameters"]["profile"], key)
        self.assertEqual(tree.selected_id, session.result.solid_id)
        self.assertNotIn(key, [row[0] for row in tree._visible])
        row = tree.winfo_height() - tree._step // 2
        tree.event_generate("<ButtonPress-1>", x=tree._step + 5, y=row)
        tree.event_generate("<ButtonRelease-1>", x=tree._step + 5, y=row)
        self.assertIn(key, [row[0] for row in tree._visible])

    def test_cut_preview_across_two_beam_edges(self):
        import math
        from build123d import Box, Compound, Face, Plane, Pos, Wire
        from app import create_window
        from manifestcad.model_3d.results.sketch_profile import SketchProfile
        from manifestcad.ui.viewport.feature_preview import FeaturePreview

        root, frame = create_window()
        self.addCleanup(root.destroy)
        root.update()
        # Two 4 mm thick beams joined at the back. A circle straddles the front edge.
        body = Box(8, 10, 12) - Pos(0, -2, 0) * Box(10, 10, 4)
        plane = Plane(origin=(0, -5, -8))
        profile = SketchProfile(plane, (Face(Wire.make_circle(2, plane)),))
        preview = FeaturePreview(frame, profile, "subtract", body)
        self.addCleanup(preview.clear)
        preview.update(20)
        outline = preview._outline
        self.assertTrue(frame.context.IsDisplayed(outline, 0))
        self.assertAlmostEqual(Compound.cast(outline.Shape()).volume, math.pi * 2**2 * 20)
        removed = Compound.cast(preview._shape.Shape())
        self.assertEqual(len(removed.solids()), 2)
        self.assertAlmostEqual(removed.volume, 2 * math.pi * 2**2 / 2 * 4)
        self.assertAlmostEqual(removed.volume, body.volume - (body - removed).volume)
        preview.update(1)
        self.assertIsNone(preview._shape)
        self.assertFalse(frame.context.IsDisplayed(outline))
        short_outline = preview._outline
        self.assertAlmostEqual(Compound.cast(short_outline.Shape()).volume, math.pi * 2**2)
        preview.clear()
        self.assertFalse(frame.context.IsDisplayed(short_outline))

    def test_ctrl_click_measurements(self):
        from pathlib import Path
        from OCP.Graphic3d import Graphic3d_ZLayerId_TopOSD
        from OCP.V3d import V3d_Zneg
        from app import create_window

        path = Path(__file__).resolve().parents[1] / "examples" / "l_bracket.json"
        root, frame = create_window(path)
        self.addCleanup(root.destroy)
        root.update()
        frame.focus_force()
        root.update()
        changes = []
        frame.bind("<<SelectionChanged>>", lambda event: changes.append(frame.selection.selected))

        def click(point, ctrl=False):
            x, y = frame.view.Convert(*point) if len(point) == 3 else point
            press = "<Control-ButtonPress-1>" if ctrl else "<ButtonPress-1>"
            frame.event_generate(press, x=x, y=y)
            # Ctrl can be released before the mouse button.
            frame.event_generate("<ButtonRelease-1>", x=x, y=y)
            root.update()

        def measure(expected, dy=0):
            menu = frame.menu
            frame.event_generate("<ButtonPress-3>", x=920, y=200)
            root.update()
            x = menu.winfo_x() + menu.winfo_width() // 2 - round(145 * menu._scale)
            y = menu.winfo_y() + menu.winfo_height() // 2 + round(dy * menu._scale)
            frame.event_generate("<ButtonRelease-3>", x=x, y=y)
            root.update()
            self.assertFalse(menu.winfo_ismapped())
            if expected is not None:
                label = frame.measurements._items[-1]
                self.assertEqual(label.Text().ToExtString().strip(), expected)

        foot = (40., 20., 6.)
        upright = (6., 20., 30.)
        edge = (80., 20., 6.)
        click(foot)
        first, = frame.selection.selected
        click(upright, ctrl=True)
        self.assertEqual(len(frame.selection.selected), 2)
        measure("Angle  90.00°")
        annotation = tuple(frame.measurements._items)
        self.assertEqual(len(annotation), 3)
        click(edge, ctrl=True)
        self.assertCountEqual([pick.kind for pick in frame.selection.selected], ["face", "face", "edge"])
        click(edge, ctrl=True)
        click(upright, ctrl=True)
        self.assertEqual(frame.selection.selected, (first,))
        click((5, 5), ctrl=True)
        self.assertEqual(len(changes), 5)
        self.assertEqual(frame.selection.selected, (first,))

        frame.camera.snap_to(V3d_Zneg)
        self.wait_for_camera(root, frame)
        click((40., 20., 0.), ctrl=True)
        self.assertEqual(len(frame.selection.selected), 2)
        self.assertTrue(all(frame.context.IsDisplayed(item) for item in annotation))
        frame.event_generate("<Escape>")
        root.update()
        self.assertFalse(frame.measurements.active)
        self.assertTrue(all(not frame.context.IsDisplayed(item) for item in annotation))
        self.assertEqual(len(frame.selection.selected), 2)
        measure("Distance  6.00 mm")
        pinned = tuple(frame.measurements._items)
        label_point = pinned[-1].Position().Coord()
        before = frame.view.Convert(*label_point)
        frame.camera.isometric()
        self.wait_for_camera(root, frame)
        self.assertNotEqual(frame.view.Convert(*label_point), before)
        frame.camera.pan(35, -20)
        frame.camera.zoom_at(450, 280, 1)
        self.wait_for_camera(root, frame)
        self.assertEqual(pinned[-1].Position().Coord(), label_point)
        self.assertTrue(all(frame.context.IsDisplayed(item) for item in pinned))
        measure(None, dy=60)  # Measure → Clear retains both selected faces.
        self.assertFalse(frame.measurements.active)
        self.assertEqual(len(frame.selection.selected), 2)
        frame.camera.snap_to(V3d_Zneg)
        self.wait_for_camera(root, frame)
        click((40., 20., 0.))
        self.assertEqual(len(frame.selection.selected), 1)
        self.assertNotEqual(frame.selection.selected, (first,))
        click((5, 5))
        self.assertEqual(frame.selection.selected, ())
        self.assertEqual(len(changes), 8)
        # Annotation controls remain available without any selection or hover.
        self.assertFalse(frame.measurements.active)
        click((40., 20., 0.))
        face, = frame.selection.selected
        measure(f"Area  {face.shape.area:.2f} mm²")
        click((5, 5))
        label = frame.measurements._items[-1]
        self.assertEqual(label.ZLayer(), Graphic3d_ZLayerId_TopOSD)
        self.assertFalse(frame.view.Viewer().ZLayerSettings(label.ZLayer()).ToEnableDepthTest())
        self.assertTrue(frame.measurements.active)
        measure(None)
        self.assertFalse(frame.measurements.active)

    def test_camera_view_modes_preserve_picks_and_distinguish_hidden_edges(self):
        from pathlib import Path
        from app import create_window
        from OCP.Image import Image_PixMap
        from OCP.V3d import V3d_Zneg

        root, frame = create_window(Path(__file__).resolve().parents[1] / "examples" / "l_bracket.json")
        self.addCleanup(root.destroy)
        root.update()
        view = frame.view
        view.SetProj(V3d_Zneg)
        view.FitAll(0.15)
        camera = view.Proj(), view.At(), view.Camera().Scale()
        x, y = view.Convert(40., 20., 0.)
        frame.event_generate("<ButtonPress-1>", x=x, y=y)
        frame.event_generate("<ButtonRelease-1>", x=x, y=y)
        face, = frame.selection.selected
        frame.context.ClearDetected(True)
        self.assertEqual(frame.view_mode, "shaded")
        for mode in ("wireframe", "partial", "line", "partial", "shaded"):
            frame.set_view_mode(mode)
            self.assertEqual((view.Proj(), view.At(), view.Camera().Scale()), camera)
            self.assertEqual(frame.selection.selected, (face,))
            self.assertEqual(view.ComputedMode(), mode in ("partial", "line"))
            self.assertTrue(frame.context.IsDisplayed(frame._body, int(mode == "shaded")))
        frame.select_owner(None)

        def hidden_pixels():
            # From underneath, the foot hides the long inside corner at X=6.
            image = Image_PixMap()
            self.assertTrue(view.ToPixMap(image, *view.Window().Size()))
            x, y = view.Convert(6., 20., 6.)
            background = image.PixelColor(x + 10, y).GetRGB().Red()
            return sum(any(abs(image.PixelColor(i, j).GetRGB().Red() - background) > 0.05
                           for i in range(x-2, x+3)) for j in range(y-50, y+50))

        frame.set_view_mode("wireframe")
        self.assertEqual(hidden_pixels(), 100)
        frame.set_view_mode("partial")
        root._refresh()
        self.assertEqual(frame.view_mode, "partial")
        self.assertTrue(0 < hidden_pixels() < 100)
        frame.set_view_mode("line")
        self.assertEqual(hidden_pixels(), 0)

    def test_radial_menu_on_bracket(self):
        from pathlib import Path

        from app import create_window

        root, frame = create_window(Path(__file__).resolve().parents[1] / "examples" / "l_bracket.json")
        self.addCleanup(root.destroy)
        frame.focus_force()
        root.update()
        menu = frame.menu

        def press(point):
            frame.event_generate("<ButtonPress-3>", x=point[0], y=point[1])
            root.update()
            self.assertTrue(menu.winfo_ismapped())

        def move(dx, dy, release=False):
            x = menu.winfo_x() + menu.winfo_width() // 2 + round(dx * menu._scale)
            y = menu.winfo_y() + menu.winfo_height() // 2 + round(dy * menu._scale)
            gesture = "<ButtonRelease-3>" if release else "<B3-Motion>"
            frame.event_generate(gesture, x=x, y=y)
            root.update()

        def labels():
            return [menu.itemcget(i, "text") for i in menu.find_all() if menu.type(i) == "text"]

        foot = frame.view.Convert(40., 20., 6.)
        upright = frame.view.Convert(6., 20., 30.)
        orientation = frame.view.Proj()
        press(foot)
        self.assertCountEqual(labels(), ["Sketch", "Select", "Measure", "Camera"])
        start = frame.selection.hovered
        move(70, 0)
        self.assertIn("Normal to", labels())
        move(130, -75)
        self.assertEqual(frame.view.Proj(), orientation)
        move(0, 0)
        self.assertNotIn("Normal to", labels())
        move(0, 70)
        self.assertIn("Pick", labels())
        move(0, 145, release=True)
        self.assertEqual(frame.selection.selected, (start,))
        self.assertFalse(menu.winfo_ismapped())
        self.assertEqual(frame.view.Proj(), orientation)

        # A hover on the upright cannot turn a single committed pick into a pair.
        press(upright)
        move(-64, 0)
        self.assertIn("Area", labels())
        self.assertNotIn("Distance", labels())
        self.assertNotIn("Angle", labels())
        move(-145, 0, release=True)
        self.assertFalse(menu.winfo_ismapped())
        label = frame.measurements._items[-1]
        self.assertEqual(label.Text().ToExtString().strip(), f"Area  {start.shape.area:.2f} mm²")
        frame.event_generate("<Escape>")
        root.update()
        self.assertFalse(frame.measurements.active)
        self.assertEqual(frame.selection.selected, (start,))

        press(upright)
        move(0, -80)
        self.assertIn("Coincident", labels())
        self.assertIn("Offset", labels())
        move(60, -145, release=True)
        self.assertFalse(root.sketch.active)
        self.assertEqual(frame.selection.selected, (start,))

        # A rolled orbit must not carry its tilt into the right-hand elevation.
        frame.view.SetUp(0., 0.25, 1.)
        press(frame.view.Convert(6., 20., 30.))
        move(130, -75, release=True)
        self.wait_for_camera(root, frame)
        self.assertAlmostEqual(frame.view.Proj()[0], 1)
        self.assertEqual(frame.view.Up(), (0., 0., 1.))
        self.assertEqual(frame.selection.selected, (start,))
        self.assertIsNone(frame.selection.hovered)

        # Empty space falls back to the selected foot. Escape disarms a pending release.
        press((6, 6))
        move(130, -75)
        frame.event_generate("<Escape>")
        root.update()
        self.assertFalse(menu.winfo_ismapped())
        move(130, -75, release=True)
        self.assertAlmostEqual(frame.view.Proj()[0], 1)
        press((6, 6))
        move(130, -75, release=True)
        self.wait_for_camera(root, frame)
        self.assertAlmostEqual(frame.view.Proj()[2], 1)
        self.assertEqual(frame.view.Up(), (0., 1., 0.))
        press((6, 6))
        move(0, 145, release=True)
        self.assertEqual(frame.selection.selected, ())

        press((6, 6))
        self.assertCountEqual(labels(), ["Tree", "Camera"])
        frame.event_generate("<ButtonRelease-3>", x=6, y=6)
        root.update()
        self.assertFalse(menu.winfo_ismapped())
        self.assertTrue(root.operation_tree.winfo_ismapped())

    def test_circle_on_selected_face_and_tree_reentry(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from app import create_window

        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "part.json"
        example = Path(__file__).resolve().parents[1] / "examples" / "l_bracket.json"
        path.write_bytes(example.read_bytes())
        root, frame = create_window(path)
        self.addCleanup(root.destroy)
        frame.focus_force()
        root.update()

        def click(point):
            for gesture in ("<ButtonPress-1>", "<ButtonRelease-1>"):
                frame.event_generate(gesture, x=point[0], y=point[1])
            root.update()

        def command(point, dx, dy):
            frame.event_generate("<ButtonPress-3>", x=point[0], y=point[1])
            root.update()
            menu = frame.menu
            x = menu.winfo_x() + menu.winfo_width() // 2 + round(dx * menu._scale)
            y = menu.winfo_y() + menu.winfo_height() // 2 + round(dy * menu._scale)
            frame.event_generate("<ButtonRelease-3>", x=x, y=y)
            root.update()

        def saved():
            return json.loads(path.read_bytes())["operations"][-1]

        view = frame.view
        orientation = view.Proj()
        click(view.Convert(6., 20., 36.))
        command(view.Convert(40., 20., 6.), -58, -140)
        self.wait_for_camera(root, frame)
        self.assertTrue(root.sketch.active)
        self.assertAlmostEqual(view.Proj()[0], 1)
        self.assertEqual(saved()["parameters"]["geometry"], [])
        self.assertEqual(saved()["parameters"]["plane"]["type"], "coincident")
        centre = view.Convert(6., 20., 32.)
        command((310, 300), 142, -33)
        self.assertIsNone(root.sketch.anchor)
        frame.event_generate("<Motion>", x=centre[0], y=centre[1])
        root.update()
        self.assertTrue(root.sketch.find_withtag("tool"))
        self.assertFalse(root.sketch.find_withtag("preview"))
        click(centre)
        frame.event_generate("<Motion>", x=centre[0]+36, y=centre[1])
        root.update()
        self.assertTrue(root.sketch.find_withtag("preview"))
        self.assertEqual(saved()["parameters"]["geometry"], [])
        click(view.Convert(6., 23., 32.))
        circle, = saved()["parameters"]["geometry"]
        self.assertEqual(circle["constraint"], "default")
        self.assertAlmostEqual(circle["centre"][0], 20, delta=0.12)
        self.assertAlmostEqual(circle["centre"][1], 32, delta=0.12)
        self.assertAlmostEqual(circle["radius"], 3, delta=0.12)
        # A second circle uses a single drag, without reopening Shapes.
        start = view.Convert(6., 20., 40.)
        end = view.Convert(6., 22., 40.)
        frame.event_generate("<ButtonPress-1>", x=start[0], y=start[1])
        frame.event_generate("<B1-Motion>", x=end[0], y=end[1])
        root.update()
        self.assertTrue(root.sketch.find_withtag("preview"))
        self.assertEqual(saved()["parameters"]["geometry"], [circle])
        frame.event_generate("<ButtonRelease-1>", x=end[0], y=end[1])
        root.update()
        second = saved()["parameters"]["geometry"][1]
        self.assertAlmostEqual(second["centre"][1], 40, delta=0.12)
        self.assertAlmostEqual(second["radius"], 2, delta=0.12)
        self.assertEqual(root.sketch.tool, "circle")
        click(view.Convert(6., 20., 24.))
        frame.event_generate("<Escape>")
        root.update()
        self.assertTrue(root.sketch.active)
        self.assertIsNone(root.sketch.anchor)
        self.assertIsNone(root.sketch.tool)
        self.assertFalse(root.sketch.find_withtag("tool"))
        click(centre)
        self.assertEqual(len(saved()["parameters"]["geometry"]), 2)
        command(centre, 0, -145)
        self.wait_for_camera(root, frame)
        self.assertFalse(root.sketch.active)
        for a, b in zip(view.Proj(), orientation):
            self.assertAlmostEqual(a, b)

        frame.event_generate("<F5>")
        root.update()
        tree = root.operation_tree
        label, = [i for i in tree.find_all() if tree.type(i) == "text"
                  and tree.itemcget(i, "text") == saved()["name"]]
        x, y = tree.coords(label)
        for _ in range(2):
            click((tree.winfo_x() + round(x) + 5, tree.winfo_y() + round(y)))
        self.wait_for_camera(root, frame)
        self.assertEqual(root.sketch.operation_id, saved()["id"])
        self.assertAlmostEqual(view.Proj()[0], 1)
        centre = view.Convert(6., 20., 20.)
        command(centre, 142, -33)
        click(centre)
        click(view.Convert(6., 22., 20.))
        self.assertEqual(saved()["parameters"]["geometry"][0], circle)
        self.assertEqual(len(saved()["parameters"]["geometry"]), 3)
        frame.event_generate("<Escape>")
        self.assertTrue(root.sketch.active)
        frame.event_generate("<Escape>")
        self.wait_for_camera(root, frame)
        self.assertFalse(root.sketch.active)

    def test_sketch_uses_model_vertex_and_edge_in_either_pick_order(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from app import create_window
        from manifestcad.parametric_model import ParametricModel

        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "references.json"
        model = ParametricModel.create(path)
        model.add_operation("box", {"position": [-7, -5, 0], "dimensions": [14, 10, 3]})
        root, frame = create_window(path)
        self.addCleanup(root.destroy)
        root.update()
        sketch = root.sketch
        key = root.session.create_sketch({"type": "datum", "name": "XY"})
        root.session.add_entity(key, {"type": "line", "start": [-4, 2], "end": [3, 1]})
        root._refresh()
        sketch.enter(key)
        self.wait_for_camera(root, frame)

        def click(position, modifier=""):
            x, y = position
            frame.event_generate(f"<{modifier}ButtonPress-1>", x=x, y=y)
            frame.event_generate("<ButtonRelease-1>", x=x, y=y)
            root.update()

        def apply(kind):
            x, y, w, h, _ = next(hit for hit in sketch._hits if hit[-1] == kind)
            click((round(x+w/2), round(y+h/2)))

        frame.camera.zoom_at(450, 320, -3)
        self.wait_for_camera(root, frame)
        corner = sketch._screen((-7, 5))
        frame.event_generate("<Motion>", x=corner[0], y=corner[1])
        root.update()
        hovered = sketch._under_pointer
        self.assertEqual(hovered[1], "point")
        click(corner)
        self.assertEqual(sketch._selected, [hovered])
        self.assertTrue(sketch._selected, (corner, sketch._projected))
        self.assertFalse(sketch._moving)
        click(sketch._screen((-4, 2)), "Control-")
        self.assertIn("coincident", sketch._relations, (sketch._selected, sketch._free))
        apply("coincident")
        self.assertNotIn((0, "start"), sketch._free)
        click(corner, "Alt-")
        self.assertEqual(sketch._selected[0][1], "point")
        click(sketch._screen((3, 1)))
        click(sketch._screen((7, 0)), "Control-")
        apply("midpoint")
        self.assertNotIn((0, "end"), sketch._free)
        self.assertEqual(sketch._screen(sketch._geometry[0]["end"]), sketch._screen((7, 0)))
        self.assertEqual(len(root.session.result.profiles[key].open_edges), 1)
        sketch._set_tool("line")
        click(sketch._screen((-7, -5)))
        click(sketch._screen((0, -2)))
        sketch._set_tool(None)
        self.assertNotIn((1, "start"), sketch._free)
        self.assertEqual(sketch._constraints[-1]["type"], "coincident")
        self.assertEqual(len(root.session.result.profiles[key].open_edges), 2)
        sketch._set_tool("line")
        click(sketch._screen((-3, -4)))
        click(sketch._screen((4, -4)))
        sketch._set_tool(None)
        click(sketch._screen((0, -4)))
        click(sketch._screen((0, -5)), "Control-")
        self.assertIn("line_distance", sketch._relations)

        def check_parallel_icon(action):
            x, y, w, h, _ = next(hit for hit in sketch._hits if hit[-1] == action)
            lines = [i.coords for i in sketch.find_withtag("constraint")
                     if i.kind == "line" and all(x <= px <= x+w and y <= py <= y+h
                                                  for px, py in zip(i.coords[::2], i.coords[1::2]))]
            self.assertEqual(len(lines), 2)
            self.assertGreaterEqual(abs(lines[0][0] - lines[1][0]), 8)
            self.assertGreaterEqual(abs(lines[0][2] - lines[1][2]), 8)

        check_parallel_icon("parallel")
        apply("parallel")
        check_parallel_icon(len(sketch._constraints)-1)
        click(sketch._screen((0, -5)))
        click(sketch._screen((0, -4)), "Control-")
        apply("line_distance")
        self.assertAlmostEqual(float(sketch._size.get()), 1, delta=.05)
        sketch._size.set("1.5")
        sketch._apply_size()
        root.update()
        for part in ("start", "end"):
            self.assertAlmostEqual(sketch._geometry[2][part][1], -3.5, places=6)
        self.assertEqual(sketch._constraints[-1]["type"], "line_distance")
        self.assertTrue(sketch.find_withtag("dimension"))

        # Both ends are deliberately a few pixels off the projected edges.
        sketch._set_tool("line")
        mx, my = sketch._screen((0, 5))
        frame.event_generate("<Motion>", x=mx+3, y=my+2)
        root.update()
        self.assertTrue(any("Midpoint" in item.options.get("text")
                            for item in sketch.find_withtag("snap") if item.kind == "text"))
        click((mx+3, my+2))
        ex, ey = sketch._screen((7, 3))
        click((ex-3, ey))
        sketch._set_tool(None)
        self.assertEqual([c["type"] for c in sketch._constraints[-2:]], ["midpoint", "on_line"])
        self.assertNotIn((3, "start"), sketch._free)
        self.assertIn((3, "end"), sketch._free)
        self.assertAlmostEqual(sketch._geometry[3]["end"][0], 7)
        x, y = sketch._screen(sketch._geometry[3]["end"])
        vx, vy = sketch._screen((7, 5))
        frame.event_generate("<ButtonPress-1>", x=x, y=y)
        frame.event_generate("<B1-Motion>", x=vx-3, y=vy+2)
        root.update()
        self.assertTrue(sketch.find_withtag("snap"))
        frame.event_generate("<ButtonRelease-1>", x=vx-3, y=vy+2)
        root.update()
        self.assertNotIn((3, "end"), sketch._free)
        self.assertEqual(sketch._constraints[-1]["type"], "coincident")
        root.session.reload()
        links = root.session.model.get_operation(key)["parameters"]["constraints"][-3:]
        self.assertTrue(all(isinstance(c["refs"][1][0], dict) for c in links))

    def test_driving_dimension_editor_and_label(self):
        import math
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from app import create_window
        from manifestcad.parametric_model import ParametricModel

        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "dimension.json"
        ParametricModel.create(path)
        root, frame = create_window(path)
        self.addCleanup(root.destroy)
        root.update()
        sketch = root.sketch
        key = root.session.create_sketch({"type": "datum", "name": "XY"})
        root.session.add_entity(key, {"type": "line", "start": [-5, 0], "end": [5, 0]})
        root.session.add_circle(key, (-2, 3), 1)
        root._refresh()
        sketch.enter(key)
        self.wait_for_camera(root, frame)

        def click(x, y, *, ctrl=False):
            press = "<Control-ButtonPress-1>" if ctrl else "<ButtonPress-1>"
            for gesture in (press, "<ButtonRelease-1>"):
                frame.event_generate(gesture, x=round(x), y=round(y))
            root.update()

        def button(kind):
            x, y, w, h, _ = next(hit for hit in sketch._hits if hit[-1] == kind)
            click(x+w/2, y+h/2)

        def length(geometry):
            return math.dist(geometry[0]["start"], geometry[0]["end"])

        saved = path.read_bytes()
        click(*sketch._screen((0, 0)))
        button("distance")
        bar = sketch._size_bar
        self.assertTrue(bar.winfo_ismapped())
        self.assertEqual(root.winfo_containing(bar.entry.winfo_rootx()+6, bar.entry.winfo_rooty()+6), bar.entry)
        self.assertEqual(bar.units.cget("text"), "mm")
        self.assertEqual(float(bar.entry.get()), 10)
        self.assertTrue(bar.entry.selection_present())
        bar.entry.focus_force()
        root.update()
        sketch._size.set("0")
        bar.entry.event_generate("<Return>")
        root.update()
        self.assertTrue(sketch._size_error)
        self.assertEqual(path.read_bytes(), saved)
        sketch._size.set("12.5")
        sketch.after(150, root.quit)
        root.mainloop()
        self.assertAlmostEqual(length(sketch._trial), 12.5)
        self.assertEqual(path.read_bytes(), saved)
        bar.entry.event_generate("<Return>")
        root.update()
        self.assertFalse(bar.winfo_ismapped())
        self.assertAlmostEqual(length(sketch._geometry), 12.5)
        arrows = sketch.find_withtag("dimension")
        self.assertTrue(any(i.kind == "line" and i.options.get("arrow") == "both"
                            for i in arrows))
        self.assertIn("12.5 mm", [i.options.get("text") for i in arrows if i.kind == "text"])
        saved = path.read_bytes()
        button(0)
        self.assertEqual(float(bar.entry.get()), 12.5)
        sketch._size.set("7")
        bar.entry.event_generate("<Escape>")
        root.update()
        self.assertEqual(path.read_bytes(), saved)
        self.assertFalse(bar.winfo_ismapped())
        button(0)
        sketch._size.set("9.25")
        next(child for child in bar.winfo_children() if child.winfo_class() == "Button"
             and child.cget("text") == "Apply").invoke()
        root.update()
        root.session.reload()
        parameters = root.session.model.get_operation(key)["parameters"]
        self.assertAlmostEqual(length(parameters["geometry"]), 9.25)
        self.assertEqual(len(parameters["constraints"]), 1)
        self.assertEqual(parameters["constraints"][0]["value"], 9.25)
        click(*sketch._screen((-1, 3)))
        button("radius")
        self.assertEqual(float(bar.entry.get()), 1)
        sketch._size.set("1.25")
        bar.entry.event_generate("<Return>")
        root.update()
        self.assertAlmostEqual(sketch._geometry[1]["radius"], 1.25)
        click(*sketch._screen((-2, 3)))
        click(*sketch._screen((2, 0)), ctrl=True)
        button("point_distance")
        self.assertEqual(float(bar.entry.get()), 3)
        sketch._size.set("4")
        bar.entry.event_generate("<Return>")
        root.update()
        labels = [i.options.get("text") for i in sketch.find_withtag("dimension")
                  if i.kind == "text"]
        self.assertCountEqual(labels, ["9.25 mm", "R 1.25 mm", "4 mm"])
        self.assertEqual([hit[-1] for hit in sketch._hits], [0, 1, 2])

    def test_constraint_buttons_and_drag_in_sketch(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from app import create_window
        from manifestcad.parametric_model import ParametricModel

        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "constraints.json"
        ParametricModel.create(path)
        root, frame = create_window(path)
        self.addCleanup(root.destroy)
        root.update()
        sketch = root.sketch
        key = root.session.create_sketch({"type": "datum", "name": "XY"})
        root.session.add_entity(key, {"type": "line", "start": [-8, 0], "end": [8, 0]})
        root._refresh()
        sketch.enter(key)
        self.wait_for_camera(root, frame)

        def click(position, ctrl=False):
            x, y = position
            frame.event_generate("<Control-ButtonPress-1>" if ctrl else "<ButtonPress-1>", x=x, y=y)
            frame.event_generate("<ButtonRelease-1>", x=x, y=y)
            root.update()

        def apply(kind):
            x, y, w, h, _ = next(hit for hit in sketch._hits if hit[-1] == kind)
            click((round(x+w/2), round(y+h/2)))

        frame.camera.pan(20, 15)
        # The model line stays resident. Its screen-sized handles must move
        # with the camera before the final frame of a wheel gesture.
        root.update()
        structure = sketch.lines.structure

        def moving_handle():
            x, y = sketch._screen((-8, 0))
            self.assertTrue(any(i.kind == "oval" and i.coords[:2] == (x-4, y-4)
                                for i in sketch.find_withtag("constraint")))
            self.assertIs(sketch.lines.structure, structure)
            return x, y

        before_zoom = moving_handle()
        frame.camera.zoom_at(423, 253, 1)
        samples = self.wait_for_camera(root, frame, moving_handle)
        self.assertTrue(samples - {before_zoom, moving_handle()})

        def view_points():
            return sketch._screen((-3, 2)), sketch._screen((3, -2))

        before = view_points()
        sketch._set_tool("line")
        click(sketch._screen((-4, 3)))
        click(sketch._screen((4, 5)))
        sketch._set_tool(None)
        self.assertEqual(len(sketch._geometry), 2)
        self.assertEqual(view_points(), before)

        start, end = sketch._screen((-8, 0)), sketch._screen((8, 0))
        frame.event_generate("<Motion>", x=start[0]+4, y=start[1])
        self.assertEqual(sketch._under_pointer, (0, "start"))
        click(start)
        self.assertEqual(sketch._selected, [(0, "start")])
        apply("fix")
        self.assertNotIn((0, "start"), sketch._free)
        click(start)
        click(end, ctrl=True)
        self.assertEqual(set(sketch._relations), {"horizontal", "vertical", "distance"})
        click(sketch._screen((0, 0)))
        self.assertEqual(set(sketch._relations), {"horizontal", "vertical", "distance"})
        apply("horizontal")
        frame.event_generate("<ButtonPress-1>", x=end[0], y=end[1])
        for gesture in ("<B1-Motion>", "<ButtonRelease-1>"):
            frame.event_generate(gesture, x=end[0]+30, y=end[1]+20)
            root.update()
        self.assertGreater(sketch._geometry[0]["end"][0], 8)
        self.assertEqual(view_points(), before)
        self.assertAlmostEqual(sketch._geometry[0]["end"][1], 0, places=6)
        self.assertEqual([hit[-1] for hit in sketch._hits], [0, 1])
        click(sketch._screen((0, 0)))
        self.assertEqual(set(sketch._relations), {"distance"})
        click(sketch._screen((0, 4)))
        self.assertEqual(set(sketch._relations), {"horizontal", "vertical", "distance"})
        apply("vertical")
        line = sketch._geometry[1]
        self.assertAlmostEqual(line["start"][0], line["end"][0], places=6)
        x, y = sketch._screen(line["end"])
        frame.event_generate("<ButtonPress-1>", x=x, y=y)
        frame.event_generate("<ButtonRelease-1>", x=x+25, y=y-30)
        root.update()
        moved = sketch._geometry[1]
        self.assertGreater(moved["end"][1], line["end"][1])
        self.assertAlmostEqual(moved["start"][0], moved["end"][0], places=6)

        midpoint = sketch._screen((0, 0))
        click(midpoint)
        apply("construction")
        self.assertTrue(sketch._geometry[0]["construction"])
        sketch._set_tool("line")
        self.assertTrue(any(item.kind == "stroke" and item.coords[3] == (9, 4, 2, 4)
                            for item in sketch.find_withtag("constraint")))
        self.assertIsNotNone(sketch.lines.structure)
        sketch._set_tool(None)
        click(midpoint)
        apply("construction")
        self.assertFalse(sketch._geometry[0]["construction"])
        click(midpoint)
        frame.focus_force()
        root.update()
        frame.event_generate("<Delete>")
        root.update()
        self.assertEqual(sketch._geometry, [moved])
        self.assertEqual([item["type"] for item in sketch._constraints], ["vertical"])
        # Removing a relationship must not interrupt the pointer gesture.
        from unittest.mock import patch
        with patch("tkinter.messagebox.askyesno", side_effect=AssertionError("Unexpected confirmation")):
            apply(0)
            self.assertEqual(sketch._constraints, [])
            self.assertEqual(sketch._geometry, [moved])
            centre = sketch._screen(tuple((a+b)/2 for a, b in zip(moved["start"], moved["end"])))
            click(centre)
            apply("vertical")
            x, y, w, h, _ = next(hit for hit in sketch._hits if hit[-1] == 0)
            frame.event_generate("<Motion>", x=round(x+w/2), y=round(y+h/2))
            root.update()
            frame.event_generate("<Delete>")
            root.update()
            self.assertEqual(sketch._constraints, [])
            self.assertEqual(len(sketch._geometry), 1)
        click(sketch._screen(tuple((a+b)/2 for a, b in zip(moved["start"], moved["end"]))))
        apply("delete")
        self.assertEqual(sketch._geometry, [])
        self.assertEqual(sketch._constraints, [])

    def test_sketch_shape_edges_fillet_and_shortcuts(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from app import create_window
        from manifestcad.parametric_model import ParametricModel

        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "shapes.json"
        ParametricModel.create(path)
        root, frame = create_window(path)
        self.addCleanup(root.destroy)
        root.update()
        sketch = root.sketch
        key = root.session.create_sketch({"type": "datum", "name": "XY"})
        root._refresh()
        sketch.enter(key)
        self.wait_for_camera(root, frame)
        frame.focus_force()
        root.update()

        def point(gesture, position):
            frame.event_generate(gesture, x=position[0], y=position[1])
            root.update()

        def click(position):
            point("<ButtonPress-1>", position)
            point("<ButtonRelease-1>", position)

        def set_number(value):
            bar = sketch._size_bar
            self.assertTrue(bar.winfo_ismapped())
            bar.entry.focus_force()
            bar.entry.delete(0, "end")
            bar.entry.insert(0, value)
            bar.entry.event_generate("<Return>")
            root.update()

        def shortcut(combo):
            frame.focus_force()
            root.update()
            frame.event_generate(f"<{combo}>")
            root.update()

        sketch._set_tool("arc")
        click((240, 245))
        click((320, 245))
        self.assertEqual(sketch._local_count, 0)
        click((240, 165))
        self.assertEqual(sketch._geometry[0]["type"], "arc")
        sketch._set_tool("rectangle", "corner")
        click((400, 220))
        click((600, 340))
        shortcut("Escape")
        self.assertEqual(sketch._local_count, 5)
        click((494, 220))
        self.assertEqual(sketch._selected, [(1, "body")])
        point("<Control-ButtonPress-1>", (600, 274))
        point("<ButtonRelease-1>", (600, 274))
        self.assertEqual(sketch._selected, [(1, "body"), (2, "body")])
        self.assertIn("Fillet", sketch.commands()["Sketch"])
        x, y, w, h, _ = next(hit for hit in sketch._hits if hit[-1] == "fillet")
        click((round(x+w/2), round(y+h/2)))
        self.assertIsNotNone(sketch._fillet_pair)
        radius = frame.view.Convert(23)
        set_number(str(radius))
        self.assertIsNone(sketch._dimension_index, sketch._size_error)
        self.assertEqual(sketch._geometry[5]["type"], "arc")
        self.assertEqual(sketch._constraints[-1]["type"], "radius")
        self.assertAlmostEqual(sketch._constraints[-1]["value"], radius)
        sketch.commands()["Shapes"]["Polygon"]()
        root.update()
        set_number("2")
        self.assertTrue(sketch._size_bar.winfo_ismapped())
        set_number("5")
        self.assertEqual(sketch.tool, "polygon")
        click((330, 470))
        click((380, 470))
        shortcut("Escape")
        self.assertEqual(sketch._local_count, 11)
        self.assertEqual(sketch._constraints[-1]["type"], "regular")
        # Copy every side of the closed profile, retaining the regular relation.
        for i in range(6, 11):
            side = sketch._geometry[i]
            mid = [(a+b)/2 for a, b in zip(side["start"], side["end"])]
            x, y = sketch._screen(mid)
            point("<Control-ButtonPress-1>" if i != 6 else "<ButtonPress-1>", (x, y))
            point("<ButtonRelease-1>", (x, y))
        self.assertEqual(sketch._selected_entities(), set(range(6, 11)))
        shortcut("Control-c")
        shortcut("Control-v")
        self.assertEqual(sketch._selected_entities(), set(range(11, 16)))
        self.assertEqual(len(root.session.result.profiles[key].faces), 3)
        self.assertEqual(sketch._constraints[-1]["refs"], [[i, "body"] for i in range(11, 16)])
        click((314, 214))
        self.assertEqual(sketch._selected, [(0, "body")])
        shortcut("Control-c")
        shortcut("Control-v")
        self.assertEqual(sketch._local_count, 17)
        shortcut("Control-d")
        self.assertEqual(sketch._local_count, 18)
        self.assertNotEqual(sketch._geometry[16]["start"], sketch._geometry[17]["start"])
        root.session.reload()
        self.assertEqual(len(root.session.model.get_operation(key)["parameters"]["geometry"]), 18)

    def test_shapes_modes_and_snap_distance_during_a_line_chain(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from app import create_window

        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "drawing.json"
        example = Path(__file__).resolve().parents[1] / "examples" / "l_bracket.json"
        path.write_bytes(example.read_bytes())
        root, frame = create_window(path)
        self.addCleanup(root.destroy)
        root.update()
        sketch = root.sketch
        key = root.session.create_sketch({"type": "datum", "name": "XY"})
        root._refresh()
        sketch.enter(key)
        self.wait_for_camera(root, frame)
        frame.focus_force()
        root.update()

        def point(gesture, position):
            frame.event_generate(gesture, x=position[0], y=position[1])
            root.update()

        def click(position):
            point("<ButtonPress-1>", position)
            point("<ButtonRelease-1>", position)

        def choose(dx, dy):
            point("<ButtonPress-3>", (460, 310))
            menu = frame.menu
            x = menu.winfo_x() + menu.winfo_width() // 2 + round(dx * menu._scale)
            y = menu.winfo_y() + menu.winfo_height() // 2 + round(dy * menu._scale)
            point("<B3-Motion>", (x, y))
            point("<ButtonRelease-3>", (x, y))

        def entities():
            return root.session.model.get_operation(key)["parameters"]["geometry"]

        # A shallow diagonal must preserve both snapped endpoints. Previously
        # the shorter axis was stretched to match the longer one.
        choose(62, -132)
        click((337, 324))
        click((433, 356))
        guide, = entities()
        choose(235, -27)
        self.assertEqual(sketch.modes["circle"], "corner")
        point("<ButtonPress-1>", (341, 327))
        point("<B1-Motion>", (428, 360))
        self.assertTrue(sketch.find_withtag("snap"))
        box, = [item.coords for item in sketch.find_withtag("preview")
                if item.kind == "line" and len(item.coords) == 10]
        self.assertEqual(box[:2], tuple(sketch._screen(guide["start"])))
        self.assertEqual(box[4:6], tuple(sketch._screen(guide["end"])))
        self.assertTrue(any(item.kind == "stroke" and item.coords[0]["type"] == "circle"
                            for item in sketch.find_withtag("preview")))
        point("<ButtonRelease-1>", (428, 360))
        _, circle = entities()
        for mid, a, b in zip(circle["centre"], guide["start"], guide["end"]):
            self.assertAlmostEqual(mid, (a + b) / 2)
        self.assertAlmostEqual(8 * circle["radius"] ** 2,
                               sum((a - b)**2 for a, b in zip(guide["start"], guide["end"])))
        choose(142, 33)
        self.assertEqual(sketch.tool, "square")
        self.assertEqual(sketch.modes["square"], "centred")
        click((620, 330))
        click((660, 370))
        square = entities()[2:6]
        self.assertEqual([edge["type"] for edge in square], ["line"]*4)
        self.assertTrue(any(item["type"] == "equal" for item in sketch._constraints))
        centre = [(x+y)/2 for x, y in zip(square[0]["start"], square[2]["start"])]
        self.assertEqual(sketch._screen(centre), (620, 330))

        choose(223, 79)
        self.assertEqual(sketch.modes["square"], "corner")
        choose(142, 33)
        self.assertEqual(sketch.modes["square"], "corner")
        choose(142, -33)
        self.assertEqual(sketch.modes["circle"], "corner")
        choose(223, -79)
        self.assertEqual(sketch.modes["circle"], "centred")
        self.assertEqual(sketch.modes["square"], "corner")

        choose(62, -132)
        self.assertEqual(sketch.tool, "line")
        # The same pointer position reads the live setting, without changing zoom.
        # Offset away from the guide itself as well as its midpoint. A shallow
        # offset along the line is now a valid point-on-line snap.
        cx, cy = sketch._screen(circle["centre"])
        nearby = (cx, cy - 7)
        root.settings["snap_distance_px"] = 3
        point("<Motion>", nearby)
        self.assertFalse(sketch.find_withtag("snap"))
        root.settings["snap_distance_px"] = 12
        point("<Motion>", nearby)
        self.assertTrue(sketch.find_withtag("snap"))
        click(nearby)
        self.assertEqual(sketch.anchor, tuple(circle["centre"]))
        click((460, 470))
        click((575, 375))
        first, second = entities()[6:]
        self.assertEqual(first["start"], circle["centre"])
        self.assertEqual(second["start"], first["end"])
        self.assertEqual(second["end"], square[3]["start"])
        self.assertEqual(tuple(second["end"]), sketch.anchor)
        self.assertEqual(len(root.session.result.profiles[key].open_edges), 3)  # Guide plus two segments.
        frame.event_generate("<Escape>")
        root.update()
        self.assertIsNone(sketch.tool)
        choose(62, -132)
        click((462, 472))
        self.assertEqual(sketch.anchor, tuple(first["end"]))
        self.assertTrue(any(c["type"] == "coincident" and c["refs"] == [[7, "start"], [6, "end"]]
                            for c in sketch._constraints))
        root.session.reload()
        self.assertEqual(root.session.model.get_operation(key)["parameters"]["geometry"],
                         [guide, circle, *square, first, second])

        # A sketch consumed by an extrusion stages its chain until the loop closes.
        sketch.finish()
        self.wait_for_camera(root, frame)
        profile_id = root.session.model.operations[4]["id"]
        sketch.enter(profile_id)
        self.wait_for_camera(root, frame)
        choose(62, -132)
        before = path.read_bytes()
        origin = sketch._screen((16, 27))
        click(origin)
        click(sketch._screen((24, 27)))
        click(sketch._screen((20, 34)))
        self.assertEqual(path.read_bytes(), before)
        self.assertTrue(sketch.find_withtag("pending"))
        click((origin[0] + 5, origin[1]))
        edges = root.session.model.get_operation(profile_id)["parameters"]["geometry"][-3:]
        self.assertEqual(edges[-1]["end"], edges[0]["start"])
        self.assertEqual([c["type"] for c in sketch._constraints[-3:]], ["coincident"] * 3)
        self.assertFalse(sketch.find_withtag("pending"))
        self.assertFalse(root.session.result.profiles[profile_id].open_edges)
        self.assertNotEqual(path.read_bytes(), before)

    def test_bracket_tree_edit(self):
        import json
        import math
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from app import create_window
        from manifestcad.ui.operations.operation_editor import OperationEditor

        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "part.json"
        example = Path(__file__).resolve().parents[1] / "examples" / "l_bracket.json"
        path.write_bytes(example.read_bytes())
        root, frame = create_window(path)
        self.addCleanup(root.destroy)
        root.update()
        tree = root.operation_tree
        scale = frame.view.Camera().Scale()
        volume = root.session.result.solid.volume

        def labels():
            return [tree.itemcget(item, "text") for item in tree.find_all()
                    if tree.type(item) == "text"]

        step = tree.winfo_height() // len(labels())
        x = tree.winfo_x() + 4 * step
        y = tree.winfo_y() + labels().index("Upright pattern") * step + step // 2
        for _ in range(2):
            frame.event_generate("<ButtonPress-1>", x=x, y=y)
            frame.event_generate("<ButtonRelease-1>", x=x, y=y)
            root.update()
        self.assertTrue(root.sketch.active)
        self.wait_for_camera(root, frame)
        frame.focus_force()
        root.update()
        frame.event_generate("<F2>")
        root.update()
        editor, = [w for w in root.winfo_children() if isinstance(w, OperationEditor)]
        editor.name.set("M8 pattern")
        params = json.loads(editor.parameters.get("1.0", "end-1c"))
        for circle in params["geometry"]:
            circle["radius"] = 4.5
        editor.parameters.delete("1.0", "end")
        editor.parameters.insert("1.0", json.dumps(params))
        editor.save()
        self.wait_for_camera(root, frame)
        self.assertFalse(editor.winfo_exists(), editor.error.get())
        self.assertEqual(labels()[-2:], ["Upright holes", "M8 pattern"])
        self.assertEqual(tree.selected_id, "upright_profile")
        self.assertEqual(frame.view.Camera().Scale(), scale)
        removed = 4 * math.pi * (4.5 ** 2 - 3.25 ** 2) * 6
        self.assertAlmostEqual(root.session.result.solid.volume, volume - removed)
        saved = json.loads(path.read_bytes())
        self.assertEqual(saved["operations"][4]["parameters"], params)

        saved["timeline"]["cursor"] = 4
        path.write_text(json.dumps(saved), encoding="utf-8")
        frame.focus_force()
        root.update()
        frame.event_generate("<F5>")
        root.update()
        self.assertEqual(root.session.model.cursor, 4)
        self.assertEqual(len(labels()), 7)
        self.assertAlmostEqual(root.session.result.solid.volume, volume + 4 * math.pi * 3.25 ** 2 * 6)

    def test_hover_arrows_seek_through_features_in_document_order(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from app import create_window

        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "history.json"
        example = Path(__file__).resolve().parents[1] / "examples" / "l_bracket.json"
        path.write_bytes(example.read_bytes())
        root, frame = create_window(path)
        self.addCleanup(root.destroy)
        root.update()
        tree = root.operation_tree
        session = root.session
        volume = session.result.solid.volume
        history = session.model.operations
        scale = frame.view.Camera().Scale()

        def row(key):
            return next(i for i, item in enumerate(tree._visible) if item[0] == key)

        def jump(key):
            i = row(key)
            y = tree.winfo_y() + i * tree._step + tree._step // 2
            frame.event_generate("<Motion>", x=tree.winfo_x() + 3 * tree._step, y=y)
            root.update()
            left, _, right, _ = tree.bbox("history")
            x = tree.winfo_x() + (left + right) // 2
            for event in ("<Motion>", "<ButtonPress-1>", "<ButtonRelease-1>"):
                frame.event_generate(event, x=x, y=y)
            root.update()
            self.assertEqual(session.model.operations, history)
            self.assertEqual(frame.view.Camera().Scale(), scale)
            self.assertFalse(tree.find_withtag("history"))
            self.assertEqual(tree.bbox("timeline")[1] // tree._step, row(key))

        self.assertFalse(tree.find_withtag("history"))
        jump(history[3]["id"])
        self.assertEqual(session.model.cursor, 4)
        self.assertGreater(session.result.solid.volume, volume)
        for op in history[4:]:
            self.assertEqual(tree.itemcget(f"label{row(op['id'])}", "fill"), "#848b8c")
        jump(history[4]["id"])
        self.assertEqual(session.model.cursor, 5)
        self.assertIn(history[4]["id"], session.result.profiles)
        self.assertEqual(session.result.solid_id, history[3]["id"])
        jump(None)
        self.assertIsNone(session.result.solid)
        self.assertEqual(session.model.cursor, 0)
        jump(history[-1]["id"])
        root.session.reload()
        self.assertEqual(session.model.cursor, len(history))
        self.assertAlmostEqual(session.result.solid.volume, volume)

    def test_operation_tree_overlay(self):
        from app import create_window

        root, frame = create_window()
        self.addCleanup(root.destroy)
        root.update()
        tree = root.operation_tree

        def labels():
            return [tree.itemcget(item, "text") for item in tree.find_all()
                    if tree.type(item) == "text"]

        def camera():
            return frame.view.Proj(), frame.view.At(), frame.view.Camera().Scale()

        def click_row(index, *, icon=False):
            step = tree.winfo_height() // len(labels())
            x = tree._indent + round(step * (1.25 if icon else 0.5))
            y = index * step + step // 2
            # Transparent areas pass native pointer events to the viewport.
            x += tree.winfo_x()
            y += tree.winfo_y()
            frame.event_generate("<Motion>", x=x, y=y)
            frame.event_generate("<ButtonPress-1>", x=x, y=y)
            frame.event_generate("<ButtonRelease-1>", x=x, y=y)
            root.update()

        self.assertTrue(tree.winfo_ismapped())
        self.assertEqual(frame.winfo_width(), root.winfo_width())
        # The example autosaves and may have additional user sketches after the hole.
        expanded = labels()
        self.assertEqual(expanded[:4], ["Drilled cube", "Base", "Cut hole", "Hole profile"])
        collapsed = expanded[:3] + expanded[4:]
        before = camera()
        click_row(2, icon=True)
        self.assertEqual(tree.selected_id, "cut")
        self.assertEqual(labels(), expanded)
        click_row(2)
        self.assertEqual(labels(), collapsed)
        frame.focus_force()
        root.update()
        for visible in (False, True):
            frame.event_generate("<KeyPress-t>")
            root.update()
            self.assertEqual(tree.winfo_ismapped(), visible)
            self.assertEqual(camera(), before)
            self.assertEqual(frame.winfo_width(), root.winfo_width())
        self.assertEqual(labels(), collapsed)
        click_row(2)
        click_row(3)
        self.assertEqual(labels(), expanded)
        self.assertEqual(tree.selected_id, "hole_profile")
        self.assertEqual(frame.selection.selected, ())
        self.assertEqual(camera(), before)

    def test_orientation_cube_snaps_all_sides_without_selecting_the_widget(self):
        from app import create_window
        from OCP.Graphic3d import Graphic3d_ZLayerId_Top
        from OCP.Prs3d import Prs3d_TypeOfHighlight_LocalDynamic
        from manifestcad.ui.viewport.orientation_cube import CORNER_OFFSET

        root, frame = create_window()
        self.addCleanup(root.destroy)
        root.update()
        view = frame.view
        self.assertTrue(frame.context.IsDisplayed(frame._benchy))
        self.assertTrue(frame._benchy.IsInfinite())
        self.assertGreater(frame._orientation_cube.BoxTransparency(), 0)
        self.assertLess(frame._orientation_cube.BoxTransparency(), 1)
        self.assertEqual(frame._benchy.ZLayer(), frame._orientation_cube.ZLayer())
        hover = frame.context.HighlightStyle(Prs3d_TypeOfHighlight_LocalDynamic)
        self.assertEqual(hover.ZLayer(), Graphic3d_ZLayerId_Top)
        self.assertNotEqual(hover.ZLayer(), frame._orientation_cube.ZLayer())

        def click(x, y):
            frame.event_generate("<ButtonPress-1>", x=x, y=y)
            frame.event_generate("<ButtonRelease-1>", x=x, y=y)
            root.update()

        click(*view.Convert(2., 2., 10.))
        selected = frame.selection.selected
        self.assertEqual(len(selected), 1)
        frame.camera.pan(20, 15)
        frame.camera.zoom_at(423, 253, 1)
        self.wait_for_camera(root, frame)

        # From opposite diagonal views the same three screen locations expose
        # opposite world faces. Resize halfway through to check corner anchoring.
        for sign in (1, -1):
            if sign < 0:
                root.geometry("640x480")
                root.update()
            for dx, dy, axis in (
                (0, -26, (0, 0, 1)),       # top / bot
                (-26, 12, (0, -1, 0)),     # front / back
                (26, 12, (1, 0, 0)),       # right / left
            ):
                with self.subTest(sign=sign, axis=axis):
                    view.SetProj(sign, -sign, sign)
                    view.SetUp(0, 0, 1)
                    view.Redraw()
                    target, scale = view.At(), view.Camera().Scale()
                    x = CORNER_OFFSET + dx
                    y = frame.winfo_height() - CORNER_OFFSET + sign * dy
                    frame.event_generate("<Motion>", x=x, y=y)
                    self.assertIsNone(frame.selection.hovered)
                    click(x, y)
                    self.wait_for_camera(root, frame)
                    self.assertEqual(view.Proj(), tuple(sign * value for value in axis))
                    self.assertEqual(view.Up(), (0, sign, 0) if axis[2] else (0, 0, 1))
                    for a, b in zip(view.At(), target):
                        self.assertAlmostEqual(a, b)
                    self.assertAlmostEqual(view.Camera().Scale(), scale)
                    self.assertEqual(frame.selection.selected, selected)

    def test_camera_controls(self):
        from app import create_window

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
        scales = self.wait_for_camera(root, frame, lambda: view.Camera().Scale())
        zoomed = view.Camera().Scale()
        self.assertLess(zoomed, scale)
        self.assertTrue(any(zoomed < value < scale for value in scales))
        frame.event_generate("<MouseWheel>", x=300, y=240, delta=-120)
        self.wait_for_camera(root, frame)
        self.assertAlmostEqual(view.Camera().Scale(), scale)

        for delta in (120, 120, -120):
            frame.event_generate("<MouseWheel>", x=300, y=240, delta=delta)
        self.wait_for_camera(root, frame)
        self.assertAlmostEqual(view.Camera().Scale(), zoomed)

        root.geometry("620x460")
        root.update()
        self.assertEqual(view.Window().Size(), (frame.winfo_width(), frame.winfo_height()))

    def test_orbit_and_close_interrupt_camera_motion(self):
        from OCP.V3d import V3d_Zpos
        from app import create_window

        root, frame = create_window()
        camera = frame.camera
        try:
            root.update()
            camera.snap_to(V3d_Zpos)
            self.assertTrue(camera.moving)
            before = frame.view.Proj()
            frame.event_generate("<ButtonPress-1>", x=400, y=300)
            frame.event_generate("<B1-Motion>", x=470, y=340)
            frame.event_generate("<ButtonRelease-1>", x=470, y=340)
            self.assertFalse(camera.moving)
            self.assertNotEqual(frame.view.Proj(), before)

            frame.event_generate("<MouseWheel>", x=300, y=240, delta=120)
            self.assertTrue(camera.moving)
        finally:
            root.destroy()
        self.assertFalse(camera.moving)

    def test_zoom_refines_circular_rim_and_preserves_edge_picking(self):
        import math
        from pathlib import Path
        from app import create_window
        from build123d import Solid
        from manifestcad.model_3d import BuildResult
        from OCP.BRep import BRep_Tool
        from OCP.TopLoc import TopLoc_Location
        from OCP.V3d import V3d_Zpos

        root, frame = create_window(Path(__file__).resolve().parents[1] / "examples" / "l_bracket.json")
        self.addCleanup(root.destroy)
        root.update()
        radius = 18.
        cylinder = Solid.make_cylinder(radius, 50)
        frame.display(BuildResult(cylinder, "boss", {}, {}))
        view = frame.view
        view.SetProj(V3d_Zpos)

        def triangles():
            return sum(BRep_Tool.Triangulation_s(face.wrapped, TopLoc_Location()).NbTriangles()
                       for face in cylinder.faces())

        def rim(angle):
            return view.Convert(radius * math.sin(angle), radius * math.cos(angle), 50.)

        initial = triangles()
        x, y = rim(0)
        frame.event_generate("<ButtonPress-1>", x=x, y=y)
        frame.event_generate("<ButtonRelease-1>", x=x, y=y)
        picked, = frame.selection.selected
        self.assertEqual(picked.kind, "edge")
        for _ in range(3):
            frame.camera.zoom_at(*rim(0), 18)
            self.wait_for_camera(root, frame)
        self.assertGreater(triangles(), initial * 2)
        self.assertEqual(frame.selection.selected, (picked,))
        x, y = rim(0.021)
        frame.event_generate("<Motion>", x=x, y=y)
        self.assertEqual(frame.selection.hovered, picked)
        frame.event_generate("<Control-ButtonPress-1>", x=x, y=y)
        frame.event_generate("<ButtonRelease-1>", x=x, y=y)
        self.assertEqual(frame.selection.selected, ())
        # Just inside the refined rim the end face is still easy to select.
        frame.event_generate("<Motion>", x=x, y=y+80)
        self.assertEqual(frame.selection.hovered.kind, "face")
        self.assertAlmostEqual(cylinder.volume, math.pi * radius**2 * 50)

    def drilled_cube(self):
        """Later demo features can cover or shrink the bore used by the picking probes."""
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from app import create_window, DEMO_PART
        from manifestcad.parametric_model import ParametricModel

        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "drilled.json"
        cube = ParametricModel.load(DEMO_PART).active_document(cursor=3)
        ParametricModel.create(path, document=cube)
        return create_window(path)

    def test_hover_and_pick_drilled_cube(self):
        from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_VERTEX

        root, frame = self.drilled_cube()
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
            preview = frame.selection.hovered
            self.assertIsNotNone(preview)
            self.assertTrue(preview.shape.wrapped.IsSame(hovered))
            click(x, y)
            self.assertEqual(frame.selection.selected, (preview,))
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
        self.assertIsNone(frame.selection.hovered)
        self.assertEqual(frame.selection.selected[0].kind, "edge")
        click(5, 5)
        self.assertEqual(frame.selection.selected, ())
        self.assertEqual(context.NbSelected(), 0)

    def test_normal_to_selected_face_and_clear_on_rebuild(self):
        from manifestcad.model_3d import BuildResult
        from manifestcad.ui import SelectionState

        root, frame = self.drilled_cube()
        self.addCleanup(root.destroy)
        root.update()
        view = frame.view
        changes = []
        frame.bind("<<SelectionChanged>>", lambda event: changes.append(frame.selection.selected))

        def select(point):
            x, y = view.Convert(*point)
            frame.event_generate("<ButtonPress-1>", x=x, y=y)
            frame.event_generate("<ButtonRelease-1>", x=x, y=y)
            self.assertEqual(len(frame.selection.selected), 1)
            self.assertEqual(changes[-1], frame.selection.selected)
            return frame.selection.selected[0]

        self.assertFalse(frame.normal_to_selection())
        view.SetProj(-0.78, 0.35, 0.52)
        view.FitAll(0.15)
        before = view.Proj()
        self.assertEqual(select((7, 5, 9)).kind, "face")
        self.assertFalse(frame.normal_to_selection())  # Curved bore wall
        self.assertEqual(select((0, 5, 10)).kind, "edge")
        self.assertFalse(frame.normal_to_selection())
        self.assertEqual(view.Proj(), before)

        top = select((2, 2, 10))
        self.assertIsNotNone(top.solid_id)
        frame.event_generate("<Motion>", x=5, y=5)
        scale = view.Camera().Scale()
        frame.focus_force()
        root.update()
        frame.event_generate("<KeyPress-n>")
        directions = self.wait_for_camera(root, frame, lambda: view.Proj()[2])
        self.assertTrue(any(before[2] < z < 1 for z in directions))
        self.assertAlmostEqual(view.Proj()[2], 1)
        self.assertEqual(view.At(), (5, 5, 10))
        self.assertAlmostEqual(view.Camera().Scale(), scale)
        self.assertEqual(frame.selection.selected, (top,))

        # The top view also uses the same roll when the previous up was parallel.
        view.SetProj(1, 0, 0)
        view.SetUp(0, 0, 1)
        self.assertTrue(frame.normal_to_selection())
        self.wait_for_camera(root, frame)
        self.assertAlmostEqual(view.Proj()[2], 1)
        self.assertEqual(view.Up(), (0., 1., 0.))

        frame.display(BuildResult(None, None, {}, {}))
        self.assertEqual(frame.selection, SelectionState())
        self.assertEqual(changes[-1], ())
