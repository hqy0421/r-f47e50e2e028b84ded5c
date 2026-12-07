"""Launch the desktop workbench."""

import argparse
from pathlib import Path
import tkinter as tk

from .desktop import Workbench
from .exchange import load_project
from .session import Session

DEMO = Path(__file__).resolve().parents[1] / "examples" / "station.json"


def main():
    parser = argparse.ArgumentParser(description="Open the FrameCadence desktop workbench.")
    parser.add_argument("project", nargs="?", type=Path, default=DEMO)
    args = parser.parse_args()
    try:
        session = Session(load_project(args.project))
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    root = tk.Tk()
    Workbench(root, session)
    root.mainloop()


if __name__ == "__main__":
    main()
