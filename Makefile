# Makefile for Kaffeeliste - Coffee Tally List
# Usage: make [target]
#
# Available targets:
#   setup        - Set up the environment
#   run          - Run the application
#   test         - Run tests
#   docker-up    - Start with Docker
#   docker-down  - Stop Docker containers
#   clean        - Clean up generated files

.PHONY: setup run test docker-up docker-down clean lint help

# Configuration
VIRTUAL_ENV := venv
PIP = $(VIRTUAL_ENV)/bin/pip
PYTHON := python
API_PORT := 8000
TEST_DB := .test.db

help:
	@echo "Kaffeeliste - Makefile"
	@echo ""
	@echo "Available targets:"
	@echo "  make setup     - Set up the development environment"
	@echo "  make run       - Run the API server"
	@echo "  make test      - Run the test suite"
	@echo "  make docker-up - Start with Docker Compose"
	@echo "  make docker-down - Stop Docker containers"
	@echo "  make clean     - Clean up generated files"
	@echo "  make lint      - Run code style checks (if available)"

setup:
	@echo "Setting up Kaffeeliste..."
	@mkdir -p $(VIRTUAL_ENV) data
	@$(PIP) install --upgrade pip
	@$(PIP) install -r requirements.txt
	@echo "Setup complete! Run 'make run' to start the server."

run: venv-check
	@echo "Starting API server on port $(API_PORT)..."
	@uvicorn backend.main:app --host 0.0.0.0 --port $(API_PORT) & \
	PID=$$(pgrep -f "uvicorn.*backend.main"); \
	while kill -0 $$PID 2>/dev/null; do sleep 1; done; \
	echo "Server stopped"; exit 0 || true

venv-check:
	@if [ ! -d "$(VIRTUAL_ENV)" ]; then \
		echo "Creating virtual environment..."; \
		python3 -m venv $(VIRTUAL_ENV); \
	fi
	@source $(VIRTUAL_ENV)/bin/activate && pip install --upgrade pip; \
	source $(VIRTUAL_ENV)/bin/activate && pip install -r requirements.txt

test: clean-test-db
	@echo "Running tests..."
	@rm -f $(TEST_DB)
	@$(PYTHON) -m pytest tests/ -v --tb=short

clean-test-db:
	@rm -f $(TEST_DB)

docker-up:
	@echo "Starting Docker containers..."
	docker-compose up -d

docker-down:
	@echo "Stopping Docker containers..."
	docker-compose down

clean:
	@echo "Cleaning up generated files..."
	@rm -f .coffee.db .test.db
	@find . -type d -name "__pycache__" -exec rm -r {} + 2>/dev/null || true
	@find . -type f -name "*.pyc" -delete 2>/dev/null || true
	@echo "Cleanup complete."

lint:
	@if command -v black; then \
		echo "Running black formatting check..."; \
		black --check backend/ static/; \
	elif [ -f pyproject.toml ] && grep -q "black" pyproject.toml 2>/dev/null; then \
		pip install black; \
		black --check backend/ static/; \
	else \
		echo "No code formatter installed. Skipping lint check."; \
	fi
