"""Application settings for the desktop session."""


class Config(dict):
    """Dictionary-backed UI defaults, with overrides supplied at startup."""

    def __init__(self, values=None):
        super().__init__(snap_distance_px=10, drag_threshold_px=4)
        if values is not None:
            self.update(values)
