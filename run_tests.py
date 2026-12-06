#!/usr/bin/env python3
"""
Simple test runner for Kaffeeliste API.
Uses only the standard library, no external dependencies.
"""

import sqlite3
import json
import sys
import time
from urllib.request import urlopen, Request
from urllib.error import HTTPError

API_URL = "http://localhost:8000"


def make_request(method, path, json_data=None):
    """Make an API request."""
    url = f"{API_URL}{path}"
    data = None
    headers = {}
    if json_data is not None:
        data = json.dumps(json_data).encode("utf-8") if isinstance(json_data, dict) else json_data.encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = Request(url, data=data, headers=headers, method=method.upper())

    try:
        with urlopen(req, timeout=10) as response:
            return int(response.status), response.read().decode("utf-8")
    except HTTPError as e:
        return e.code, e.read().decode("utf-8")


def print_success(message):
    print(f"  ✓ {message}")


def print_failure(message):
    print(f"  ✗ {message}")


class TestResults:
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.errors = []

    def assert_(self, condition, test_name):
        if condition:
            self.passed += 1
            print_success(test_name)
        else:
            self.failed += 1
            print_failure(test_name)


def main():
    """Run the tests."""
    results = TestResults()

    print("=" * 60)
    print("Kaffeeliste API Tests")
    print("=" * 60)
    print()

    # Wait for server to be ready
    print("Waiting for server to start...")
    timeout = 30
    start_time = time.time()
    while time.time() - start_time < timeout:
        try:
            resp, _ = make_request("GET", "/health")
            if resp == 200:
                break
        except:
            pass
        time.sleep(0.5)
    else:
        print("Server did not become ready in time")
        return 1

    status, body = make_request("GET", "/api/users")
    if status != 200:
        print("Could not load users")
        return 1
    users = json.loads(body)["users"]
    if users:
        test_user_id = users[0]["id"]
    else:
        status, body = make_request(
            "POST",
            "/api/users",
            {"name": "Test Runner", "email": "test-runner@example.com"},
        )
        if status != 201:
            print(f"Could not create test user: {body}")
            return 1
        test_user_id = json.loads(body)["id"]

    # Clean up test database
    test_db = ".test.db"
    if __name__ == "__main__":
        try:
            conn = sqlite3.connect(test_db)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM lists WHERE name IN (?, ?)", ("Test List", "Temp List"))
            cursor.execute("DELETE FROM tally_events WHERE list_id IN (SELECT id FROM lists WHERE name IN (?, ?))",
                          ("Test List", "Temp List"))
            conn.commit()
            conn.close()
        except:
            pass

    # Test 1: Health check
    print("\n1. Health Check")
    status, body = make_request("GET", "/health")
    assert_ = lambda cond: results.assert_(cond, "Health check returns OK")
    assert_(status == 200, "Status is 200")

    # Test 2: Get all lists
    print("\n2. List Management")
    status, body = make_request("GET", "/api/lists")
    assert_ = lambda cond: results.assert_(cond, "Get all lists works")
    assert_(status == 200, "Status is 200")

    # Test 3: Get a specific list (should have default from config)
    status, body = make_request("GET", "/api/lists/1")
    assert_ = lambda cond: results.assert_(cond, "Get specific list works")
    assert_(status == 200, "Status is 200")

    # Test 4: Increment coffee
    print("\n3. Increment Coffee")
    status, body = make_request(
        "POST",
        "/api/lists/1/coffees/Espresso/increment",
        {"user_id": test_user_id},
    )
    assert_ = lambda cond: results.assert_(cond, "Increment returns success")
    assert_(status == 200, "Status is 200")

    # Verify count increased
    status, body = make_request("GET", "/api/lists/1")
    list_data = body.replace("'", '"')
    if 'coffee_counts' in list_data:
        import json
        data = json.loads(list_data)
        assert_ = lambda cond: results.assert_(cond, "Espresso count increased")
        assert_(data['coffee_counts'].get('Espresso', 0) == 1, "Espresso count is 1")

    # Test 5: Increment all types
    print("\n4. Increment All Coffee Types")
    for coffee_type in ['Espresso', 'Cafe Creme', 'Cappuccino', 'Latte Macchiato']:
        status, body = make_request(
            "POST",
            f"/api/lists/1/coffees/{coffee_type}/increment",
            {"user_id": test_user_id},
        )
        assert_ = lambda ct: results.assert_(ct == 200, f"Increment {ct} works"), coffee_type

    # Test 6: Decrement coffee (undo)
    print("\n5. Decrement Coffee (Undo)")
    status, body = make_request(
        "POST",
        "/api/lists/1/coffees/Espresso/decrement",
        {"user_id": test_user_id},
    )
    assert_ = lambda cond: results.assert_(cond, "Decrement returns success")
    assert_(status == 200, "Status is 200")

    # Test 7: Decrement when no tallies (should fail)
    print("\n6. Decrement with No Tallies")
    status, body = make_request(
        "POST",
        "/api/lists/1/coffees/Espresso/decrement",
        {"user_id": test_user_id},
    )
    assert_ = lambda cond: results.assert_(cond, "Decrement fails gracefully"), "Should return error when no tallies"

    # Test 8: Rename list
    print("\n7. Rename List")
    status, body = make_request("PUT", "/api/lists/1", json_data={"name": "Renamed List"})
    assert_ = lambda cond: results.assert_(cond, "Rename list works")
    assert_(status == 200, "Status is 200")

    # Test 9: Export CSV
    print("\n8. Export CSV")
    status, body = make_request("GET", "/api/lists/1/export.csv")
    assert_ = lambda cond: results.assert_(cond, "Export returns CSV")
    assert_(status == 200, "Status is 200")

    # Test 10: Reset list
    print("\n9. Reset List")
    status, body = make_request("POST", "/api/lists/1/reset")
    assert_ = lambda cond: results.assert_(cond, "Reset list works")
    assert_(status == 200, "Status is 200")

    # Test 11: Concurrent access (rapid increments)
    print("\n10. Concurrent Access")
    for _ in range(5):
        status, body = make_request(
            "POST",
            "/api/lists/1/coffees/Cappuccino/increment",
            {"user_id": test_user_id},
        )
        assert_ = lambda cond: results.assert_(cond, "Concurrent increment works"), "All increments succeed"

    # Test 12: Non-existent list returns 404
    print("\n11. Error Handling (404)")
    status, body = make_request("GET", "/api/lists/999")
    assert_ = lambda cond: results.assert_(cond, "Non-existent list returns 404")
    assert_(status == 404, "Status is 404")

    # Summary
    print()
    print("=" * 60)
    print("Test Summary")
    print("=" * 60)
    print(f"Passed: {results.passed}")
    print(f"Failed: {results.failed}")
    print()

    return 0 if results.failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
