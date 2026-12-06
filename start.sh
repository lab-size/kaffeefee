#!/bin/bash
# Start the Coffee Tally List API server
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

export PYTHONPATH="${PYTHONPATH:+${PYTHONPATH}:}${SCRIPT_DIR}"
export PYTHONDONTWRITEBYTECODE=1

# Run uvicorn with correct import paths
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
