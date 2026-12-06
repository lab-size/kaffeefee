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

    db_path = ".test.db"
    if os.path.exists(db_path):
        os.remove(db_path)

    from main import app as test_app
    from fastapi.testclient import TestClient as TC

    global app, client
    app = test_app

    global client
    client = TC(app)
    from main import create_default_lists
    create_default_lists()
    yield

    if os.path.exists(db_path):
        os.remove(db_path)


@pytest.fixture(autouse=True)
def reset_test_database(setup_test_client_and_db):
    """Keep list and tally state isolated between tests."""
    from main import create_default_lists
    create_default_lists()

    db_path = ".test.db"
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM tally_events")
    cursor.execute("DELETE FROM users")
    cursor.execute(
        "INSERT INTO users (id, name, email) VALUES (?, ?, ?)",
        (1, "Test User", "test@example.com"),
    )
    conn.commit()
    conn.close()
    yield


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
        machines = {item["name"]: item for item in data["lists"]}
        assert machines["Coffee Machine 1"]["prices"]["Espresso"] == 2.5
        assert machines["Coffee Machine 2"]["prices"]["Espresso"] == 2.75
        assert "prices" not in data

    def test_each_machine_has_its_own_coffee_types_and_prices(self):
        response = client.get("/api/lists")
        machines = {item["name"]: item for item in response.json()["lists"]}

        assert machines["Coffee Machine 1"]["coffee_types"] == [
            "Espresso",
            "Cafe Creme",
            "Cappuccino",
            "Latte Macchiato",
        ]
        assert machines["Coffee Machine 2"]["coffee_types"] == [
            "Espresso",
            "Cappuccino",
        ]
        assert machines["Coffee Machine 3"]["coffee_types"] == [
            "Cafe Creme",
            "Latte Macchiato",
        ]
        assert machines["Coffee Machine 2"]["prices"] == {
            "Espresso": 2.75,
            "Cappuccino": 3.25,
        }

    def test_old_database_is_recreated_for_machine_keys(self):
        conn = sqlite3.connect(".test.db")
        conn.execute("DROP TABLE tally_events")
        conn.execute("DROP TABLE lists")
        conn.execute(
            "CREATE TABLE lists (id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL)"
        )
        conn.execute(
            "CREATE TABLE tally_events (id INTEGER PRIMARY KEY, list_id INTEGER, coffee_type TEXT NOT NULL)"
        )
        conn.execute("INSERT INTO lists (name) VALUES ('Old List')")
        conn.execute(
            "INSERT INTO tally_events (list_id, coffee_type) VALUES (1, 'Espresso')"
        )
        conn.commit()
        conn.close()

        from main import create_default_lists, init_db
        init_db()
        create_default_lists()

        conn = sqlite3.connect(".test.db")
        columns = {row[1] for row in conn.execute("PRAGMA table_info(lists)")}
        machine_names = {
            row[0] for row in conn.execute("SELECT name FROM lists")
        }
        event_count = conn.execute("SELECT COUNT(*) FROM tally_events").fetchone()[0]
        conn.close()
        assert "machine_key" in columns
        assert machine_names == {
            "Coffee Machine 1",
            "Coffee Machine 2",
            "Coffee Machine 3",
        }
        assert event_count == 0

    def test_favicon(self):
        response = client.get("/favicon.svg")
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/svg+xml"

    def test_get_nonexistent_list(self):
        """Test getting a non-existent list returns 404."""
        response = client.get("/api/lists/999")
        assert response.status_code == 404


class TestUsers:
    def test_create_and_list_users(self):
        response = client.post(
            "/api/users",
            json={"name": "  New User  ", "email": " New.User@Example.com "},
        )
        assert response.status_code == 201
        assert response.json()["name"] == "New User"

        users_response = client.get("/api/users")
        assert users_response.status_code == 200
        assert {"id": response.json()["id"], "name": "New User"} in users_response.json()["users"]
        assert "email" not in users_response.json()["users"][0]

    def test_reject_duplicate_email_case_insensitively(self):
        response = client.post(
            "/api/users",
            json={"name": "Duplicate", "email": "TEST@example.com"},
        )
        assert response.status_code == 409

    def test_reject_invalid_email(self):
        response = client.post(
            "/api/users",
            json={"name": "Invalid", "email": "not-an-email"},
        )
        assert response.status_code == 422


class TestIncrement:
    """Tests for incrementing coffee tallies."""

    def test_increment_espresso(self):
        """Test incrementing Espresso count."""
        list_id = 1  # Use first list (Test List A)
        response = client.post(
            f"/api/lists/{list_id}/coffees/Espresso/increment",
            json={"user_id": 1},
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
        assert list_data["coffee_counts_by_user"]["Espresso"] == [
            {"user_id": 1, "name": "Test User", "count": 1}
        ]

    def test_increment_all_types(self):
        """Test incrementing all coffee types."""
        list_id = 1  # Use first list (Test List A)

        for coffee_type in ["Espresso", "Cafe Creme", "Cappuccino", "Latte Macchiato"]:
            response = client.post(
                f"/api/lists/{list_id}/coffees/{coffee_type}/increment",
                json={"user_id": 1},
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
            json={"user_id": 1},
            follow_redirects=True
        )
        assert response.status_code == 404

    def test_increment_rejects_unknown_user(self):
        response = client.post(
            "/api/lists/1/coffees/Espresso/increment",
            json={"user_id": 999},
        )
        assert response.status_code == 404

    def test_increment_invalid_coffee_type(self):
        """Test incrementing with invalid coffee type returns 400."""
        list_id = 1
        response = client.post(
            f"/api/lists/{list_id}/coffees/InvalidCoffee/increment",
            json={"user_id": 1},
            follow_redirects=True
        )

        assert response.status_code == 400

    def test_increment_rejects_coffee_type_not_available_on_machine(self):
        response = client.post(
            "/api/lists/2/coffees/Cafe%20Creme/increment",
            json={"user_id": 1},
        )
        assert response.status_code == 400

    def test_machine_price_is_used_for_tally_cost(self):
        response = client.post(
            "/api/lists/2/coffees/Espresso/increment",
            json={"user_id": 1},
        )
        assert response.status_code == 200

        list_data = client.get("/api/lists/2").json()
        assert list_data["total_cost"] == 2.75


class TestDecrement:
    """Tests for decrementing (undo) coffee tallies."""

    def test_decrement_existing_tally(self):
        """Test decrementing an existing tally."""
        list_id = 1

        # First increment to ensure we have something to decrement
        response = client.post(
            f"/api/lists/{list_id}/coffees/Espresso/increment",
            json={"user_id": 1},
            follow_redirects=True
        )

        # Now decrement
        response = client.post(
            f"/api/lists/{list_id}/coffees/Espresso/decrement",
            json={"user_id": 1},
            follow_redirects=True
        )

        assert response.status_code == 200

        # Verify count went back to zero
        response = client.get(f"/api/lists/{list_id}")
        list_data = response.json()
        assert list_data["coffee_counts"]["Espresso"] == 0

    def test_decrement_only_removes_selected_users_tally(self):
        client.post(
            "/api/lists/1/coffees/Espresso/increment",
            json={"user_id": 1},
        )
        second_user = client.post(
            "/api/users",
            json={"name": "Second User", "email": "second@example.com"},
        ).json()

        response = client.post(
            "/api/lists/1/coffees/Espresso/decrement",
            json={"user_id": second_user["id"]},
        )
        assert response.status_code == 400

        list_data = client.get("/api/lists/1").json()
        assert list_data["coffee_counts"]["Espresso"] == 1
        assert list_data["coffee_counts_by_user"]["Espresso"][0]["name"] == "Test User"

    def test_decrement_nonexistent_list(self):
        """Test decrementing on non-existent list returns 404."""
        response = client.post(
            "/api/lists/999/coffees/Espresso/decrement",
            json={"user_id": 1},
            follow_redirects=True
        )
        assert response.status_code == 404

    def test_decrement_with_no_tallies(self):
        """Test decrementing when no tallies exist returns 400."""
        list_id = 2  # Use second list (Test List B) which has no events

        response = client.post(
            f"/api/lists/{list_id}/coffees/Espresso/decrement",
            json={"user_id": 1},
            follow_redirects=True
        )

        assert response.status_code == 400

    def test_decrement_invalid_coffee_type(self):
        """Test decrementing with invalid coffee type returns 400."""
        list_id = 1
        response = client.post(
            f"/api/lists/{list_id}/coffees/InvalidCoffee/decrement",
            json={"user_id": 1},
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
            json={"user_id": 1},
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
            json={"user_id": 1},
            follow_redirects=True
        )

        response = client.get("/api/lists/1/export.csv")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/csv")

        # Verify CSV content
        csv_content = response.text
        assert "Espresso" in csv_content
        assert "Test User" in csv_content
        assert "user_name" in csv_content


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
        renamed_list = client.get(f"/api/lists/{list_id}").json()
        assert renamed_list["coffee_types"][0] == "Espresso"
        assert renamed_list["prices"]["Espresso"] == 2.5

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
                json={"user_id": 1},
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
