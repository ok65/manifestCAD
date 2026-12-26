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

    def test_ctrl_click_measurements(self):
        from pathlib import Path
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
        self.assertTrue(frame.measurements.active)
        measure(None)
        self.assertFalse(frame.measurements.active)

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
        self.assertCountEqual(labels(), ["Sketch", "Select", "Measure", "View"])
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
        self.assertCountEqual(labels(), ["Tree", "View"])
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
        command((310, 300), 145, 0)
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
        command(centre, 145, 0)
        click(centre)
        click(view.Convert(6., 22., 20.))
        self.assertEqual(saved()["parameters"]["geometry"][0], circle)
        self.assertEqual(len(saved()["parameters"]["geometry"]), 3)
        frame.event_generate("<Escape>")
        self.assertTrue(root.sketch.active)
        frame.event_generate("<Escape>")
        self.wait_for_camera(root, frame)
        self.assertFalse(root.sketch.active)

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
        choose(125, -72)
        click((337, 324))
        click((433, 356))
        guide, = entities()
        choose(235, 30)
        self.assertEqual(sketch.modes["circle"], "corner")
        point("<ButtonPress-1>", (341, 327))
        point("<B1-Motion>", (428, 360))
        self.assertTrue(sketch.find_withtag("snap"))
        box, = [sketch.coords(i) for i in sketch.find_withtag("preview")
                if sketch.type(i) == "line" and len(sketch.coords(i)) == 10]
        self.assertEqual(box[:2], list(sketch._screen(guide["start"])))
        self.assertEqual(box[4:6], list(sketch._screen(guide["end"])))
        point("<ButtonRelease-1>", (428, 360))
        _, circle = entities()
        for mid, a, b in zip(circle["centre"], guide["start"], guide["end"]):
            self.assertAlmostEqual(mid, (a + b) / 2)
        self.assertAlmostEqual(8 * circle["radius"] ** 2,
                               sum((a - b)**2 for a, b in zip(guide["start"], guide["end"])))
        choose(125, 72)
        self.assertEqual(sketch.tool, "square")
        self.assertEqual(sketch.modes["square"], "centred")
        click((620, 330))
        click((660, 370))
        square = entities()[2]
        self.assertEqual(square["type"], "rectangle")
        self.assertEqual(square["width"], square["height"])
        self.assertEqual(sketch._screen(square["centre"]), (620, 330))

        choose(188, 144)
        self.assertEqual(sketch.modes["square"], "corner")
        choose(125, 72)
        self.assertEqual(sketch.modes["square"], "corner")
        choose(145, 0)
        self.assertEqual(sketch.modes["circle"], "corner")
        choose(235, -30)
        self.assertEqual(sketch.modes["circle"], "centred")
        self.assertEqual(sketch.modes["square"], "corner")

        choose(125, -72)
        self.assertEqual(sketch.tool, "line")
        # The same pointer position reads the live setting, without changing zoom.
        nearby = (392, 340)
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
        first, second = entities()[3:]
        self.assertEqual(first["start"], circle["centre"])
        self.assertEqual(second["start"], first["end"])
        x, y = square["centre"]
        half = square["width"] / 2
        self.assertEqual(second["end"], [x - half, y - half])
        self.assertEqual(tuple(second["end"]), sketch.anchor)
        self.assertEqual(len(root.session.result.profiles[key].open_edges), 3)  # Guide plus two segments.
        frame.event_generate("<Escape>")
        root.update()
        self.assertIsNone(sketch.tool)
        choose(125, -72)
        click((462, 472))
        self.assertEqual(sketch.anchor, tuple(first["end"]))
        root.session.reload()
        self.assertEqual(root.session.model.get_operation(key)["parameters"]["geometry"],
                         [guide, circle, square, first, second])

        # A sketch consumed by an extrusion stages its chain until the loop closes.
        sketch.finish()
        self.wait_for_camera(root, frame)
        profile_id = root.session.model.operations[4]["id"]
        sketch.enter(profile_id)
        self.wait_for_camera(root, frame)
        choose(125, -72)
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

        def click_row(index):
            step = tree.winfo_height() // len(labels())
            x, y = 3 * step // 2, index * step + step // 2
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

    def test_hover_and_pick_drilled_cube(self):
        from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_VERTEX
        from app import create_window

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
        from app import create_window
        from manifestcad.model_3d import BuildResult
        from manifestcad.ui import SelectionState

        root, frame = create_window()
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
