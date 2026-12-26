class FileConflictError(RuntimeError):
    """The backing file changed since it was last read or written."""
