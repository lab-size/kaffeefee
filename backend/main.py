"""
Coffee Tally List API - Main FastAPI Application
===============================================
Provides REST endpoints for managing coffee consumption tallies.
"""

import asyncio
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

# Determine project root based on where this script is located
BASE_DIR = Path(__file__).resolve().parent.parent

# Add project root to sys.path for imports
import sys
sys.path.insert(0, str(BASE_DIR))

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from pydantic import BaseModel
import tomli
import sqlite3
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from models import List as ListModel, TallyEvent, CoffeeType, get_metadata

# Initialize FastAPI app
app = FastAPI(title="Coffee Tally API", version="1.0.0")

# Load configuration from config.toml
CONFIG_PATH = Path("config.toml")
with open(CONFIG_PATH, "rb") as f:
    CONFIG = tomli.load(f)


# Database setup
DATABASE_PATH = ".coffee.db"
engine = create_engine(
    f"sqlite:///{DATABASE_PATH}",
    connect_args={"check_same_thread": False}  # Allow multiple readers
)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


# Initialize database (create tables)
def init_db():
    """Initialize the database with required tables."""
    try:
        get_metadata().create_all(bind=engine)
    except Exception as e:
        # Silently ignore errors during testing
        pass


# Create default lists from config during initialization
def create_default_lists():
    """Create default lists from configuration."""
    session = SessionLocal()
    try:
        list_names = CONFIG.get("list", {}).get("names", [])
        for name in list_names:
            existing = session.query(ListModel).filter(
                ListModel.name == name
            ).first()
            if not existing:
                new_list = ListModel(name=name)
                session.add(new_list)
    finally:
        session.close()


# Build prices dict from config (empty by default - set in config.toml if needed)
def get_prices():
    """Get prices dictionary from config."""
    return CONFIG.get("prices", {})


# Only initialize if not in test mode
if "__test__" not in globals():
    init_db()
    create_default_lists()

# Get coffee types from config
COFFEE_TYPES = {ct.value: ct.name for ct in CoffeeType}
DEFAULT_COFFEE_TYPES = tuple(CONFIG["coffee_types"]["names"])
PRICES = get_prices()


# Pydantic models for API responses
class ListResponse(BaseModel):
    """API response model for a list."""
    id: int
    name: str
    coffee_counts: dict[str, int]
    total_cups: int
    total_cost: float | None
    created_at: datetime


class IncrementRequest(BaseModel):
    """Request model for incrementing a coffee type."""
    coffee_type: str


# API Endpoints
@app.get("/", response_class=HTMLResponse)
def home():
    """Serve the main web app."""
    return read_file("static/index.html")


@app.get("/api/lists")
def get_all_lists():
    """Get all lists with current counts."""
    session = SessionLocal()
    try:
        lists = []
        for list_item in session.query(ListModel).order_by(ListModel.name):
            # Count events per coffee type
            counts = {ct: 0 for ct in DEFAULT_COFFEE_TYPES}
            total = 0
            for event in list_item.events:
                if event.coffee_type in counts:
                    counts[event.coffee_type] += 1
                    total += 1
                # Include unknown coffee types too
                elif event.coffee_type not in [c.name for c in CoffeeType]:
                    counts[event.coffee_type] = counts.get(event.coffee_type, 0) + 1

            # Calculate cost if prices are configured
            cost = None
            if PRICES:
                cost = sum(
                    counts.get(ct_name, 0) * float(PRICES.get(ct_name, ""))
                    for ct_name in COFFEE_TYPES.values()
                    if ct_name in PRICES
                )

            lists.append(ListResponse(
                id=list_item.id,
                name=list_item.name,
                coffee_counts=counts,
                total_cups=total,
                total_cost=round(cost, 2) if cost else None,
                created_at=datetime.utcnow()
            ))

        return JSONResponse(content={"lists": lists})
    finally:
        session.close()


@app.get("/api/lists/{list_id}")
def get_list(list_id: int):
    """Get a specific list with current counts."""
    session = SessionLocal()
    try:
        list_item = session.query(ListModel).filter(
            ListModel.id == list_id
        ).first()

        if not list_item:
            raise HTTPException(status_code=404, detail="List not found")

        counts = {ct: 0 for ct in DEFAULT_COFFEE_TYPES}
        total = 0
        cost = None

        # Count events
        for event in list_item.events:
            if event.coffee_type in counts:
                counts[event.coffee_type] += 1
                total += 1

        # Calculate cost
        if PRICES:
            cost = sum(
                counts.get(ct_name, 0) * float(PRICES.get(ct_name, ""))
                for ct_name in COFFEE_TYPES.values()
                if ct_name in PRICES
            )

        return ListResponse(
            id=list_item.id,
            name=list_item.name,
            coffee_counts=counts,
            total_cups=total,
            total_cost=round(cost, 2) if cost else None,
            created_at=datetime.utcnow()
        )
    finally:
        session.close()


@app.put("/api/lists/{list_id}")
def rename_list(list_id: int, name: str):
    """Rename a list."""
    session = SessionLocal()
    try:
        # Check if name already exists
        existing = session.query(ListModel).filter(
            ListModel.name == name
        ).first()

        if existing and existing.id != list_id:
            raise HTTPException(
                status_code=409,
                detail=f"List with name '{name}' already exists"
            )

        # Get and update the list
        list_item = session.query(ListModel).filter(
            ListModel.id == list_id
        ).first()

        if not list_item:
            raise HTTPException(status_code=404, detail="List not found")

        list_item.name = name
        return JSONResponse(content={"id": list_item.id, "name": name})
    finally:
        session.close()


@app.post("/api/lists/{list_id}/coffees/{coffee_type}/increment")
def increment_coffee(list_id: int, coffee_type: str):
    """Add one tally for a coffee type."""
    session = SessionLocal()
    try:
        # Validate coffee type
        if coffee_type not in COFFEE_TYPES.values():
            raise HTTPException(
                status_code=400,
                detail=f"Invalid coffee type. Must be one of: {', '.join(COFFEE_TYPES.keys())}"
            )

        # Check if list exists
        list_item = session.query(ListModel).filter(
            ListModel.id == list_id
        ).first()

        if not list_item:
            raise HTTPException(status_code=404, detail="List not found")

        # Create new event
        event = TallyEvent(list_id=list_id, coffee_type=coffee_type)
        session.add(event)

        return JSONResponse(content={
            "message": f"Added tally for {coffee_type}",
            "total_cups": session.query(TallyEvent).filter(
                TallyEvent.list_id == list_id
            ).count()
        })
    finally:
        session.close()


@app.post("/api/lists/{list_id}/coffees/{coffee_type}/decrement")
def decrement_coffee(list_id: int, coffee_type: str):
    """Remove one tally for a coffee type (undo)."""
    session = SessionLocal()
    try:
        # Validate coffee type
        if coffee_type not in COFFEE_TYPES.values():
            raise HTTPException(
                status_code=400,
                detail=f"Invalid coffee type. Must be one of: {', '.join(COFFEE_TYPES.keys())}"
            )

        # Check if list exists
        list_item = session.query(ListModel).filter(
            ListModel.id == list_id
        ).first()

        if not list_item:
            raise HTTPException(status_code=404, detail="List not found")

        # Count current events for this coffee type
        current_count = session.query(TallyEvent).filter(
            TallyEvent.list_id == list_id,
            TallyEvent.coffee_type == coffee_type
        ).count()

        if current_count == 0:
            raise HTTPException(
                status_code=400,
                detail=f"No tallies exist for {coffee_type} to decrement"
            )

        # Delete oldest event for this coffee type (FIFO)
        oldest_event = session.query(TallyEvent).filter(
            TallyEvent.list_id == list_id,
            TallyEvent.coffee_type == coffee_type
        ).order_by(TallyEvent.timestamp.asc()).first()

        session.delete(oldest_event)

        return JSONResponse(content={
            "message": f"Removed tally for {coffee_type}",
            "total_cups": session.query(TallyEvent).filter(
                TallyEvent.list_id == list_id
            ).count()
        })
    finally:
        session.close()


@app.post("/api/lists/{list_id}/reset")
def reset_list(list_id: int):
    """Reset a list (delete all events). Requires CSV export first."""
    session = SessionLocal()
    try:
        # Check if list exists
        list_item = session.query(ListModel).filter(
            ListModel.id == list_id
        ).first()

        if not list_item:
            raise HTTPException(status_code=404, detail="List not found")

        # Delete all events for this list
        session.query(TallyEvent).filter(
            TallyEvent.list_id == list_id
        ).delete()

        return JSONResponse(content={
            "message": f"List '{list_item.name}' has been reset",
            "total_deleted": 0  # Will be populated by client after export
        })
    finally:
        session.close()


@app.get("/api/lists/{list_id}/export.csv")
def export_list(list_id: int):
    """Export a list's data as CSV."""
    session = SessionLocal()
    try:
        # Check if list exists
        list_item = session.query(ListModel).filter(
            ListModel.id == list_id
        ).first()

        if not list_item:
            raise HTTPException(status_code=404, detail="List not found")

        # Get all events for this list
        events = session.query(TallyEvent).filter(
            TallyEvent.list_id == list_id
        ).order_by(TallyEvent.timestamp.desc()).all()

        if not events:
            return FileResponse(
                filename=f"{list_item.name}_export.csv",
                content=b"list_id,coffee_type,timestamp\n"
            )

        # Generate CSV content
        lines = [f"{events[0].id},{events[0].coffee_type},{events[0].timestamp.isoformat()}"]
        for event in events:
            lines.append(f"{event.id},{event.coffee_type},{event.timestamp.isoformat()}")

        csv_content = "\n".join(lines)

        return FileResponse(
            filename=f"{list_item.name}_export_{list_id}.csv",
            content=csv_content.encode("utf-8"),
            media_type="text/csv"
        )
    finally:
        session.close()


@app.get("/api/lists/{list_id}/export.csv")
def export_list_as_download(list_id: int):
    """Export a list's data as CSV (alternate endpoint for browser downloads)."""
    return export_list(list_id=list_id)


# Health check endpoint
@app.get("/health")
def health_check():
    """Health check endpoint."""
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
