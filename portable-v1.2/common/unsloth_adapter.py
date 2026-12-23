#!/usr/bin/env python3
"""Thin common adapter shim for an already verified Unsloth scope."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from codex_adapter import main

if __name__ == "__main__":
    raise SystemExit(main("unsloth"))
