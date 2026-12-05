"""
Pytest configuration for coffee tally list tests.
"""

import os
import sys
from pathlib import Path

# Add backend to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))


def pytest_configure(config):
    """Configure pytest."""
    # Ensure we use test database
    if ".test.db" in sys.path:
        os.makedirs(".test_db", exist_ok=True)
