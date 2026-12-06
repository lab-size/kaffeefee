#!/bin/bash
# Setup script for Kaffeeliste - Coffee Tally List
# This script sets up the application for local development

set -e

echo "=========================================="
echo "  Kaffeeliste - Setup Script"
echo "=========================================="

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$SCRIPT_DIR/.."

cd "$PROJECT_ROOT"

# Create virtual environment (optional, skip if exists)
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
source venv/bin/activate

# Install dependencies
echo "Installing Python dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

# Create config.toml if it doesn't exist
if [ ! -f "$PROJECT_ROOT/config.toml" ]; then
    echo "Creating default configuration file..."
    cat > "$PROJECT_ROOT/config.toml" << 'EOF'
# Coffee Tally List Configuration
[coffee_types]
names = ["Espresso", "Cafe Creme", "Cappuccino", "Latte Macchiato"]

[default_list]
name = "My Office"

[[list]]
name = "Team A"
[[list]]
name = "Team B"
[[list]]
name = "Department 1"
[[list]]
name = "Department 2"
[[list]]
name = "Guest List"

[prices]
Espresso = 2.50
Cafe Creme = 1.50
Cappuccino = 3.00
Latte Macchiato = 3.50
EOF
    echo "Configuration file created at: $PROJECT_ROOT/config.toml"
fi

# Create data directory
echo "Creating data directory..."
mkdir -p "$PROJECT_ROOT/data"

echo ""
echo "=========================================="
echo "  Setup Complete!"
echo "=========================================="
echo ""
echo "To run the application:"
echo "  cd $PROJECT_ROOT"
echo "  source venv/bin/activate"
echo "  python backend/main.py"
echo ""
echo "Or use uvicorn directly:"
echo "  cd $PROJECT_ROOT"
echo "  source venv/bin/activate"
echo "  uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000"
echo ""
echo "The app will be available at: http://localhost:8000"
