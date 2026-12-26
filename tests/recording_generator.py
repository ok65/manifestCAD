class RecordingGenerator:
    def generate(self, document):
        # Stand-in for a future build123d adapter.
        result = [op["id"] for op in document["operations"] if op["enabled"]]
        document["operations"].clear()
        return result
