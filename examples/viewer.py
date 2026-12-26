"""Launch the same default part as the project entry point."""
from app import create_window


if __name__ == "__main__":
    window, _ = create_window()
    window.mainloop()
