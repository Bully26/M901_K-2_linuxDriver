#!/usr/bin/env python3
"""Entrypoint for the Redragon M901-2 Gaming Mouse Linux configurator."""

from __future__ import annotations

import sys

from redragon.ui.main_window import RedragonApplication


def main() -> int:
    app = RedragonApplication()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
