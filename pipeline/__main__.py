"""Module entry point: ``python -m pipeline`` calls pipeline.main:main."""

from __future__ import annotations

from pipeline.main import main

if __name__ == "__main__":
    raise SystemExit(main())
