#!/usr/bin/env python3
"""Compatibility entry point for the source-verified SUKISUKI collector.

Adjacent numeric goods IDs can expose pages before the store or artist
announces them. Do not use speculative goods IDs as publication evidence.
"""
from __future__ import annotations

import argparse
import sys

import update_sukisuki_events


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the maintained SUKISUKI collector")
    parser.add_argument("--workers", type=int, default=1, help=argparse.SUPPRESS)
    parser.parse_args()

    original_argv = sys.argv[:]
    try:
        sys.argv = [original_argv[0]]
        return update_sukisuki_events.main()
    finally:
        sys.argv = original_argv


if __name__ == "__main__":
    raise SystemExit(main())
