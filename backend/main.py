"""
Coffee Tally List API - Main FastAPI Application
===============================================
Provides REST endpoints for managing coffee consumption tallies.
"""

import csv
import io
import logging
import os
import re
import sys
from datetime import datetime
from pathlib import Path

# Change to project root if not already there
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if not str(PROJECT_ROOT).startswith(os.getcwd()):
    os.chdir(str(PROJECT_ROOT))

# Ensure project root is in sys.path for any uvicorn module-level imports
sys.path.insert(0, str(PROJECT_ROOT))

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse, Response
from pydantic import BaseModel, Field
import tomli
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

# Use absolute imports instead of relative imports to work when running from outside the project
try:
    from .models import List as ListModel, TallyEvent, User as UserModel, get_metadata
except ImportError:
    from models import List as ListModel, TallyEvent, User as UserModel, get_metadata

# Initialize FastAPI app
app = FastAPI(title="Coffee Tally API", version="1.0.0")

# Load configuration from config.toml
CONFIG_PATH = Path("config.toml")
with open(CONFIG_PATH, "rb") as f:
    CONFIG = tomli.load(f)


# Database setup
DATABASE_PATH = os.environ.get("COFFEE_DB_PATH", "/app/data/.coffee.db" if Path("/app/data").exists() else ".coffee.db")
engine = create_engine(
    f"sqlite:///{DATABASE_PATH}",
    connect_args={"check_same_thread": False}  # Allow multiple readers
)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)

# Initialize database (create tables)
def init_db():
    """Initialize the database with required tables."""
    inspector = inspect(engine)
    if inspector.has_table("lists") and "machine_key" not in {
        column["name"] for column in inspector.get_columns("lists")
    }:
        logging.getLogger(__name__).warning(
            "Resetting database with legacy list schema for machine-specific configuration"
        )
        get_metadata().drop_all(bind=engine)
    get_metadata().create_all(bind=engine)


# Create default lists from config during initialization
def create_default_lists():
    """Synchronize configured coffee machines with their tally lists."""
    session = SessionLocal()
    try:
        configured_keys = set(MACHINE_CONFIGS)
        for list_item in session.query(ListModel).all():
            if list_item.machine_key not in configured_keys:
                session.delete(list_item)

        session.flush()
        for machine in MACHINES:
            list_item = session.query(ListModel).filter(
                ListModel.machine_key == machine["id"]
            ).first()
            if list_item is None:
                list_item = ListModel(
                    name=machine["name"],
                    machine_key=machine["id"],
                )
                session.add(list_item)

        session.flush()
        for list_item in session.query(ListModel).all():
            valid_types = set(MACHINE_CONFIGS[list_item.machine_key]["coffee_types"])
            for event in list_item.events:
                if event.coffee_type not in valid_types:
                    session.delete(event)

        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


MACHINES = CONFIG.get("machines")
if not MACHINES:
    raise ValueError("config.toml must define at least one [[machines]] entry")

MACHINE_CONFIGS = {machine["id"]: machine for machine in MACHINES}
if len(MACHINE_CONFIGS) != len(MACHINES):
    raise ValueError("Machine ids in config.toml must be unique")
if len({machine["name"] for machine in MACHINES}) != len(MACHINES):
    raise ValueError("Machine names in config.toml must be unique")

for machine in MACHINES:
    coffee_types = machine.get("coffee_types", [])
    if not coffee_types or len(set(coffee_types)) != len(coffee_types):
        raise ValueError(
            f"Machine {machine['id']} must define unique coffee_types"
        )
    if not set(machine.get("prices", {})).issubset(coffee_types):
        raise ValueError(
            f"Machine {machine['id']} has prices for unconfigured coffee types"
        )

init_db()
create_default_lists()


# Pydantic models for API responses
class ListResponse(BaseModel):
    """API response model for a list."""
    id: int
    name: str
    coffee_types: list[str]
    prices: dict[str, float]
    coffee_counts: dict[str, int]
    coffee_counts_by_user: dict[str, list[dict[str, int | str]]]
    total_cups: int
    total_cost: float | None
    created_at: datetime


class UserCreateRequest(BaseModel):
    name: str = Field(max_length=100)
    email: str = Field(max_length=254)


class TallyRequest(BaseModel):
    user_id: int = Field(gt=0)


class RenameRequest(BaseModel):
    name: str


def serialize_list(list_item):
    """Build a list response including per-user tally counts."""
    machine = MACHINE_CONFIGS[list_item.machine_key]
    coffee_types = machine["coffee_types"]
    prices = {
        coffee_type: float(price)
        for coffee_type, price in machine.get("prices", {}).items()
    }
    counts = {coffee_type: 0 for coffee_type in coffee_types}
    user_counts = {coffee_type: {} for coffee_type in coffee_types}
    total = 0

    for event in list_item.events:
        if event.coffee_type not in counts:
            raise ValueError(
                f"Coffee type {event.coffee_type!r} is not configured for machine "
                f"{list_item.machine_key!r}"
            )
        counts[event.coffee_type] += 1
        total += 1

        if event.user is not None:
            coffee_users = user_counts[event.coffee_type]
            user_entry = coffee_users.setdefault(
                event.user_id,
                {"user_id": event.user_id, "name": event.user.name, "count": 0},
            )
            user_entry["count"] += 1

    cost = (
        sum(counts[coffee_type] * price for coffee_type, price in prices.items())
        if prices
        else None
    )

    response_item = ListResponse(
        id=list_item.id,
        name=list_item.name,
        coffee_types=coffee_types,
        prices=prices,
        coffee_counts=counts,
        coffee_counts_by_user={
            coffee_type: list(users.values())
            for coffee_type, users in user_counts.items()
        },
        total_cups=total,
        total_cost=round(cost, 2) if cost else None,
        created_at=datetime.utcnow(),
    )
    return (
        response_item.model_dump()
        if hasattr(response_item, "model_dump")
        else response_item.dict()
    )


def require_user(session, user_id):
    """Return a registered user or raise a 404 response."""
    user = session.query(UserModel).filter(UserModel.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


# API Endpoints
@app.get("/", response_class=HTMLResponse)
def home():
    """Serve the main web app."""
    return FileResponse(PROJECT_ROOT / "static" / "index.html")


@app.get("/favicon.svg", include_in_schema=False)
def favicon():
    """Serve the browser tab icon."""
    return FileResponse(PROJECT_ROOT / "static" / "favicon.svg", media_type="image/svg+xml")


@app.get("/api/users")
def get_users():
    """List users without exposing their email addresses."""
    session = SessionLocal()
    try:
        users = session.query(UserModel).order_by(UserModel.name).all()
        return {"users": [{"id": user.id, "name": user.name} for user in users]}
    finally:
        session.close()


@app.post("/api/users", status_code=201)
def create_user(request: UserCreateRequest):
    """Create a no-login user profile."""
    name = request.name.strip()
    email = request.email.strip().lower()
    if not name:
        raise HTTPException(status_code=422, detail="Name is required")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(status_code=422, detail="A valid email address is required")

    session = SessionLocal()
    try:
        if session.query(UserModel).filter(UserModel.email == email).first():
            raise HTTPException(status_code=409, detail="Email is already registered")
        user = UserModel(name=name, email=email)
        session.add(user)
        session.commit()
        session.refresh(user)
        return {"id": user.id, "name": user.name}
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Email is already registered")
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@app.get("/api/lists")
def get_all_lists():
    """Get all lists with current counts."""
    session = SessionLocal()
    try:
        lists = [
            serialize_list(list_item)
            for list_item in session.query(ListModel).order_by(ListModel.name)
        ]

        return {"lists": lists}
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

        return serialize_list(list_item)
    finally:
        session.close()


@app.put("/api/lists/{list_id}")
def rename_list(list_id: int, request: RenameRequest):
    """Rename a list."""
    name = request.name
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
        session.commit()
        session.refresh(list_item)
        return JSONResponse(content={"id": list_item.id, "name": name})
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@app.post("/api/lists/{list_id}/coffees/{coffee_type}/increment")
def increment_coffee(list_id: int, coffee_type: str, request: TallyRequest):
    """Add one tally for a coffee type."""
    session = SessionLocal()
    try:
        list_item = session.query(ListModel).filter(
            ListModel.id == list_id
        ).first()

        if not list_item:
            raise HTTPException(status_code=404, detail="List not found")

        coffee_types = MACHINE_CONFIGS[list_item.machine_key]["coffee_types"]
        if coffee_type not in coffee_types:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid coffee type. Must be one of: {', '.join(coffee_types)}"
            )

        require_user(session, request.user_id)

        # Create new event
        event = TallyEvent(
            list_id=list_id,
            coffee_type=coffee_type,
            user_id=request.user_id,
        )
        session.add(event)
        session.commit()
        session.refresh(event)

        return JSONResponse(content={
            "message": f"Added tally for {coffee_type}",
            "total_cups": session.query(TallyEvent).filter(
                TallyEvent.list_id == list_id
            ).count()
        })
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@app.post("/api/lists/{list_id}/coffees/{coffee_type}/decrement")
def decrement_coffee(list_id: int, coffee_type: str, request: TallyRequest):
    """Remove one tally for a coffee type (undo)."""
    session = SessionLocal()
    try:
        list_item = session.query(ListModel).filter(
            ListModel.id == list_id
        ).first()

        if not list_item:
            raise HTTPException(status_code=404, detail="List not found")

        coffee_types = MACHINE_CONFIGS[list_item.machine_key]["coffee_types"]
        if coffee_type not in coffee_types:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid coffee type. Must be one of: {', '.join(coffee_types)}"
            )

        require_user(session, request.user_id)

        # Count current events for this coffee type
        current_count = session.query(TallyEvent).filter(
            TallyEvent.list_id == list_id,
            TallyEvent.coffee_type == coffee_type,
            TallyEvent.user_id == request.user_id,
        ).count()

        if current_count == 0:
            raise HTTPException(
                status_code=400,
                detail=f"No {coffee_type} tallies recorded by this user to decrement"
            )

        # Delete the oldest matching event recorded by this user.
        oldest_event = session.query(TallyEvent).filter(
            TallyEvent.list_id == list_id,
            TallyEvent.coffee_type == coffee_type,
            TallyEvent.user_id == request.user_id,
        ).order_by(TallyEvent.timestamp.asc()).first()

        session.delete(oldest_event)
        session.commit()

        return JSONResponse(content={
            "message": f"Removed tally for {coffee_type}",
            "total_cups": session.query(TallyEvent).filter(
                TallyEvent.list_id == list_id
            ).count()
        })
    except Exception:
        session.rollback()
        raise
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

        deleted = session.query(TallyEvent).filter(
            TallyEvent.list_id == list_id
        ).delete(synchronize_session=False)
        session.commit()

        return JSONResponse(content={
            "message": f"List '{list_item.name}' has been reset",
            "total_deleted": deleted
        })
    except Exception:
        session.rollback()
        raise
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

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["id", "coffee_type", "timestamp", "user_id", "user_name"])
        for event in events:
            writer.writerow([
                event.id,
                event.coffee_type,
                event.timestamp.isoformat(),
                event.user_id or "",
                event.user.name if event.user else "",
            ])

        return Response(
            content=output.getvalue(),
            media_type="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="{list_item.name}_export_{list_id}.csv"'
            },
        )
    finally:
        session.close()


# Health check endpoint
@app.get("/health")
def health_check():
    """Health check endpoint."""
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
