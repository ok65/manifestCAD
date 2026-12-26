"""Launch ManifestCAD from the project root with python app.py."""
from argparse import ArgumentParser
from pathlib import Path

from manifestcad.model_3d import Build123dGenerator
from manifestcad.parametric_model import ParametricModel
from manifestcad.ui import MainWindow

DEMO_PART = Path(__file__).resolve().parent / "examples" / "demo_part.json"


def create_window(path: Path = DEMO_PART):
    """Evaluate the initial document before opening a desktop window."""
    model = ParametricModel.load(path)
    result = Build123dGenerator().build(model.active_document())
    document = model.document
    window = MainWindow(
        result, document["metadata"].get("name") or path.stem,
        operations=document["operations"], cursor=model.cursor,
    )
    return window, window.viewport


def main():
    parser = ArgumentParser(description="Open a ManifestCAD model in the desktop viewer.")
    parser.add_argument(
        "document", nargs="?", type=Path, default=DEMO_PART,
        help="model JSON file (defaults to the drilled cube)",
    )
    args = parser.parse_args()
    try:
        window, _ = create_window(args.document)
    except (OSError, ValueError) as exc:
        parser.error(f"Cannot open {args.document}: {exc}")
    window.mainloop()


if __name__ == "__main__":
    main()
