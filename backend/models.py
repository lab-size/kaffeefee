"""Database models for the coffee tally list."""

from datetime import datetime
from enum import Enum
from typing import Optional

from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, MetaData, create_engine
from sqlalchemy.orm import declarative_base, relationship

# Create the Base class
Base = declarative_base()


def get_metadata():
    """Get the SQLAlchemy metadata for table creation."""
    return Base.metadata


class CoffeeType(str, Enum):
    """Enumeration of coffee types."""
    ESPRESSO = "Espresso"
    CAFE_CREME = "Cafe Creme"
    CAPPUCCINO = "Cappuccino"
    LATTE_MACCHIATO = "Latte Macchiato"


class User(Base):
    """A no-login user profile used to attribute coffee tallies."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    email = Column(String(254), nullable=False, unique=True)

    events = relationship("TallyEvent", back_populates="user")


class TallyEvent(Base):
    """Represents a single coffee consumption event."""

    __tablename__ = "tally_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    list_id = Column(Integer, ForeignKey("lists.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    coffee_type = Column(String(50), nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationship to the parent List
    list = relationship("List", back_populates="events", foreign_keys=[list_id], lazy="selectin")
    user = relationship("User", back_populates="events", lazy="selectin")


class List(Base):
    """Represents a tally list (e.g., for one person/team/period)."""

    __tablename__ = "lists"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, unique=True)
    machine_key = Column(String(100), nullable=False, unique=True)

    events = relationship(
        "TallyEvent",
        back_populates="list",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
