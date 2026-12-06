# Coffee Tally List - Dockerfile
FROM python:3.12-slim

WORKDIR /app

# Install system dependencies (minimal for this app)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy application files
COPY config.toml ./config.toml
COPY backend/ ./backend/
COPY static/ ./static/

# Install Python dependencies
RUN pip install --no-cache-dir \
    fastapi \
    uvicorn[standard] \
    sqlalchemy \
    tomli

# Expose port
EXPOSE 8000

# Run the application
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
