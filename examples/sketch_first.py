"""Run from the project root with python -m examples.sketch_first."""
from pathlib import Path
from tempfile import TemporaryDirectory

from manifestcad.parametric_model import ParametricModel
from manifestcad.model_3d import Build123dGenerator


def main():
    generator = Build123dGenerator()
    model = ParametricModel(name="Sketch-first plate", generator=generator)
    rectangle = {"id": "r1", "type": "rectangle", "centre": [0, 0], "width": 20, "height": 10}
    sketch = model.add_operation("sketch", {
        "plane": {"type": "datum", "name": "XY"},
        "geometry": [rectangle],
        "constraints": [],
    }, operation_id="outline")

    result = generator.build(model.active_document())
    print(f"Sketch area: {result.profiles[sketch].faces[0].area:g} mm^2")
    model.add_operation("extrude", {"profile": sketch, "mode": "add", "depth": 5})
    print(f"Initial volume: {model.output_model().volume:g} mm^3")

    model.update_operation_parameters(sketch, {"geometry": [{**rectangle, "width": 30}]})
    print(f"Edited volume: {model.output_model().volume:g} mm^3")
    model.rollback()
    result = generator.build(model.active_document())
    print(f"Rolled-back sketch area: {result.profiles[sketch].faces[0].area:g} mm^2")
    model.rollforward()
    print(f"Restored volume: {model.output_model().volume:g} mm^3")

    with TemporaryDirectory() as directory:
        path = Path(directory) / "plate.json"
        model.save(path)
        reopened = ParametricModel.load(path, generator=generator)
        print(f"Reopened volume: {reopened.output_model().volume:g} mm^3")

        # The plate starts at XY. Cut all six holes along the same normal as the pad.
        holes = [
            {"type": "circle", "id": f"hole_{x}_{y}", "centre": [x, y], "radius": 1}
            for x in (-10, 0, 10) for y in (-2, 2)
        ]
        axis = {"type": "line", "id": "axis", "start": [0, -5], "end": [0, 5],
                "construction": True}
        pattern = reopened.add_operation("sketch", {
            "plane": {"type": "datum", "name": "XY"},
            "geometry": [axis, *holes],
        }, operation_id="holes")
        reopened.add_operation("extrude", {"profile": pattern, "mode": "subtract", "depth": 5})
        print(f"After one six-hole cut: {reopened.output_model().volume:g} mm^3")


if __name__ == "__main__":
    main()
