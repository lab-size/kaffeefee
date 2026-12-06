#!/usr/bin/env python3
"""Entry point for running the coffee tally list application."""

import os
import sys
from pathlib import Path

# CRITICAL: Change to project directory first if not already there
PROJECT_ROOT = Path(__file__).resolve().parent
if not str(PROJECT_ROOT).startswith(os.getcwd()):
    os.chdir(str(PROJECT_ROOT))

# Add project root to sys.path BEFORE any imports
sys.path.insert(0, str(PROJECT_ROOT))

import uvicorn
from backend.main import app

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
