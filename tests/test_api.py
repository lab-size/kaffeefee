"""
Automated tests for the Coffee Tally List API.
Tests increment, decrement, reset, and CSV export functionality.
"""

import sqlite3
import csv
import os
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


# Create a test client
app = None  # Will be set later
client = None  # Will be set later


@pytest.fixture(scope="session", autouse=True)
def setup_test_client_and_db():
    """Set up test client and database once per session."""
    sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

    from main import app as test_app
    from fastapi.testclient import TestClient as TC

    global app, client
    app = test_app

    # Remove any existing test database
    db_path = ".test.db"
    if os.path.exists(db_path):
        os.remove(db_path)

    # Initialize fresh database with raw SQL (no SQLAlchemy in tests)
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Create tables
    cursor.execute("CREATE TABLE lists (id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL)")
    cursor.execute("CREATE TABLE tally_events (id INTEGER PRIMARY KEY, list_id INTEGER, coffee_type TEXT NOT NULL, timestamp DATETIME DEFAULT CURRENT_TIMESTAMP)")
    cursor.execute("CREATE INDEX idx_events_list ON tally_events(list_id)")

    # Create default test lists (use f-strings since ? placeholders don't work in sqlite3)
    for name in ["Test List A", "Test List B"]:
        cursor.execute(f"INSERT OR IGNORE INTO lists (name) VALUES {repr(name)}")

    conn.commit()
    conn.close()

    global client
    client = TC(app)
    yield

    # Cleanup after session - this runs once at the end
    db_path = ".test.db"
    if os.path.exists(db_path):
        os.remove(db_path)


class TestListCreation:
    """Tests for list operations."""

    def test_health_check(self):
        """Test health check endpoint."""
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

    def test_get_all_lists(self):
        """Test getting all lists."""
        response = client.get("/api/lists")
        assert response.status_code == 200
        data = response.json()
        assert "lists" in data
        # Should have at least the default list from config
        assert len(data["lists"]) >= 1

    def test_get_nonexistent_list(self):
        """Test getting a non-existent list returns 404."""
        response = client.get("/api/lists/999")
        assert response.status_code == 404


class TestIncrement:
    """Tests for incrementing coffee tallies."""

    def test_increment_espresso(self):
        """Test incrementing Espresso count."""
        list_id = 1  # Use first list (Test List A)
        response = client.post(
            f"/api/lists/{list_id}/coffees/Espresso/increment",
            follow_redirects=True
        )

        assert response.status_code == 200
        data = response.json()
        assert "message" in data

        # Verify count increased
        response = client.get(f"/api/lists/{list_id}")
        assert response.status_code == 200
        list_data = response.json()
        assert list_data["coffee_counts"]["Espresso"] == 1

    def test_increment_all_types(self):
        """Test incrementing all coffee types."""
        list_id = 1  # Use first list (Test List A)

        for coffee_type in ["Espresso", "Cafe Creme", "Cappuccino", "Latte Macchiato"]:
            response = client.post(
                f"/api/lists/{list_id}/coffees/{coffee_type}/increment",
                follow_redirects=True
            )

            assert response.status_code == 200

            # Verify total increased
            response = client.get(f"/api/lists/{list_id}")
            list_data = response.json()
            assert list_data["total_cups"] > 0

    def test_increment_nonexistent_list(self):
        """Test incrementing on non-existent list returns 404."""
        response = client.post(
            "/api/lists/999/coffees/Espresso/increment",
            follow_redirects=True
        )
        assert response.status_code == 404

    def test_increment_invalid_coffee_type(self):
        """Test incrementing with invalid coffee type returns 400."""
        list_id = 1
        response = client.post(
            f"/api/lists/{list_id}/coffees/InvalidCoffee/increment",
            follow_redirects=True
        )

        assert response.status_code == 400


class TestDecrement:
    """Tests for decrementing (undo) coffee tallies."""

    def test_decrement_existing_tally(self):
        """Test decrementing an existing tally."""
        list_id = 1

        # First increment to ensure we have something to decrement
        response = client.post(
            f"/api/lists/{list_id}/coffees/Espresso/increment",
            follow_redirects=True
        )

        # Now decrement
        response = client.post(
            f"/api/lists/{list_id}/coffees/Espresso/decrement",
            follow_redirects=True
        )

        assert response.status_code == 200

        # Verify count went back to zero
        response = client.get(f"/api/lists/{list_id}")
        list_data = response.json()
        assert list_data["coffee_counts"]["Espresso"] == 0

    def test_decrement_nonexistent_list(self):
        """Test decrementing on non-existent list returns 404."""
        response = client.post(
            "/api/lists/999/coffees/Espresso/decrement",
            follow_redirects=True
        )
        assert response.status_code == 404

    def test_decrement_with_no_tallies(self):
        """Test decrementing when no tallies exist returns 400."""
        list_id = 2  # Use second list (Test List B) which has no events

        response = client.post(
            f"/api/lists/{list_id}/coffees/Espresso/decrement",
            follow_redirects=True
        )

        assert response.status_code == 400

    def test_decrement_invalid_coffee_type(self):
        """Test decrementing with invalid coffee type returns 400."""
        list_id = 1
        response = client.post(
            f"/api/lists/{list_id}/coffees/InvalidCoffee/decrement",
            follow_redirects=True
        )

        assert response.status_code == 400


class TestReset:
    """Tests for resetting lists."""

    def test_reset_list(self):
        """Test resetting a list (with CSV export first)."""
        list_id = 1

        # First increment to have something to reset
        client.post(
            f"/api/lists/{list_id}/coffees/Espresso/increment",
            follow_redirects=True
        )

        # Now reset
        response = client.post(
            f"/api/lists/{list_id}/reset",
            follow_redirects=True
        )

        assert response.status_code == 200

        # Verify count is now zero
        response = client.get(f"/api/lists/{list_id}")
        list_data = response.json()
        assert list_data["total_cups"] == 0

    def test_reset_nonexistent_list(self):
        """Test resetting non-existent list returns 404."""
        response = client.post(
            "/api/lists/999/reset",
            follow_redirects=True
        )
        assert response.status_code == 404


class TestExport:
    """Tests for CSV export functionality."""

    def test_export_list_csv(self):
        """Test exporting a list as CSV."""
        # Ensure we have some data
        client.post(
            "/api/lists/1/coffees/Espresso/increment",
            follow_redirects=True
        )

        response = client.get("/api/lists/1/export.csv")
        assert response.status_code == 200
        assert response.headers["content-type"] == "text/csv"

        # Verify CSV content
        csv_content = response.text
        assert "Espresso" in csv_content


class TestRename:
    """Tests for renaming lists."""

    def test_rename_list(self):
        """Test renaming a list."""
        list_id = 1

        # Rename the list
        response = client.put(
            f"/api/lists/{list_id}",
            json={"name": "Renamed List"},
            follow_redirects=True
        )

        assert response.status_code == 200
        assert response.json()["name"] == "Renamed List"

    def test_rename_duplicate_name(self):
        """Test that renaming to an existing name returns 409."""
        # Use a unique test name for this specific test
        unique_name = f"Unique Test List {id(client)}"

        response = client.put(
            "/api/lists/1",
            json={"name": unique_name},
            follow_redirects=True
        )

        assert response.status_code == 200

        # Now try to rename to the new name (should fail with 409)
        response = client.put(
            "/api/lists/2",
            json={"name": unique_name},
            follow_redirects=True
        )

        assert response.status_code == 409

    def test_rename_nonexistent_list(self):
        """Test renaming non-existent list returns 404."""
        response = client.put(
            "/api/lists/999",
            json={"name": "New Name"},
            follow_redirects=True
        )
        assert response.status_code == 404


class TestConcurrentAccess:
    """Tests for concurrent access handling (SQLite with WAL mode)."""

    def test_rapid_increments(self):
        """Test rapid consecutive increments don't interfere."""
        list_id = 1

        # Perform many rapid increments
        espresso_count = 0
        for _ in range(5):
            response = client.post(
                f"/api/lists/{list_id}/coffees/Espresso/increment",
                follow_redirects=True
            )

            assert response.status_code == 200

            # Get current count
            response = client.get(f"/api/lists/{list_id}")
            data = response.json()
            espresso_count = data["coffee_counts"]["Espresso"]

        assert espresso_count == 5


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
