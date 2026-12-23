"""Refresh data/*.csv. Usage: python3 collect.py [arxiv nvd github courts cfpb]

One failing source never blocks the others, and never overwrites its last good data.
"""
import importlib
import sys
import traceback

SOURCES = ["arxiv", "nvd", "github", "courts", "cfpb"]


def main(names):
    failed = []
    for name in names:
        try:
            importlib.import_module(f"collectors.{name}").collect()
            print(f"{name}: ok")
        except Exception:
            traceback.print_exc()
            failed.append(name)
    if failed:
        sys.exit(f"Kept the previous data for: {', '.join(failed)}")


if __name__ == "__main__":
    main(sys.argv[1:] or SOURCES)
