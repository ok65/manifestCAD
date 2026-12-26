"""Run once from the project root: python -m examples.create_part"""
from pathlib import Path
from build123d import export_step
from manifestcad.parametric_model import ParametricModel
from manifestcad.model_3d import Build123dGenerator


def main():
    directory = Path(__file__).parent
    model = ParametricModel.create(directory / "demo_part.json", name="Drilled cube",
                                   generator=Build123dGenerator())
    box = model.add_operation("box", {"dimensions": [10, 10, 10]}, name="Base", operation_id="base")
    sketch = model.add_operation("sketch", {
        "plane": {"feature": box, "entity": "face_top"},
        "geometry": [{"id": "c1", "type": "circle", "centre": [5, 5], "radius": 2}],
        "constraints": [],
    }, name="Hole profile", operation_id="hole_profile")
    model.add_operation("extrude", {
        "profile": sketch, "mode": "subtract", "depth": 10, "direction": "reverse",
    }, name="Cut hole", operation_id="cut")
    export_step(model.output_model(), directory / "demo_part.step")
    print("Final solid volume:", model.output_model().volume)
    model.rollback()
    print("Volume before cut:", model.output_model().volume)
    model.rollforward()


if __name__ == "__main__":
    main()
