# kaffeefee
Coffee tally list app for coworkers
# Kaffeeliste - Coffee Tally List ☕

A simple web app to replace the paper tally sheet next to the coffee machine. People tap a button to add a tally mark for each coffee they drink.

## Features

- **3 configured machines** - Track coffee tallies separately for physical coffee machines
- **Machine-specific coffee menus and prices** - Configure each machine independently
- **One-tap increments** - Large touch targets for mobile/tablet use
- **No-login user profiles** - Create a profile with name and email, then select who is using the device
- **Per-user attribution** - Each tally records its user and lists show counts by person
- **Undo functionality** - Remove tally marks to correct mistakes
- **Configurable names & prices** - Customize list names and optional coffee prices
- **CSV export** - Export data before resetting a list
- **Responsive design** - Works on phones, tablets, and desktops
- **Dark/light mode** - Automatically adapts to system preferences

## Project Structure

```
coffee/
├── backend/
│   ├── main.py          # FastAPI application
│   └── models.py        # SQLAlchemy models
├── static/
│   └── index.html       # Frontend (HTML/CSS/JS)
├── config.toml          # Configuration file
├── tests/
│   └── test_api.py      # API tests
├── requirements.txt     # Python dependencies
├── Dockerfile           # Container definition
├── docker-compose.yml   # Docker Compose setup
└── README.md            # This file
```

## Quick Start with Docker

```bash
# Clone or navigate to the project directory
cd /home/simon/github/coffee

# Start with default configuration
docker-compose up -d

# Access at http://localhost:8000
open http://localhost:8000
```

Create an account from the user selector by providing a name and email, then select that profile before recording coffees. There are no passwords or sign-in: the selected profile is remembered in that browser, and identities are self-reported and unverified. Emails are stored to prevent duplicate accounts but are not returned by the user-list API. Existing tally data may be deleted when upgrading to the machine-specific configuration.

## Local Development

### Prerequisites

- Python 3.10+
- pip or poetry

### Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Configure (edit config.toml first)

# Run the application
python backend/main.py

# Or with uvicorn
cd /home/simon/github/coffee
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

### Start Tests

```bash
# Run tests with pytest
pytest tests/ -v
```

## Configuration

Edit `config.toml` to customize the application:

### Coffee Machines

Each `[[machines]]` entry defines a stable machine ID, display name, coffee types, and optional prices. Prices omitted from a machine are not shown or included in its total cost.

```toml
[[machines]]
id = "machine-1"
name = "Coffee Machine 1"
coffee_types = ["Espresso", "Cafe Creme", "Cappuccino", "Latte Macchiato"]
prices = { Espresso = 2.50, "Cafe Creme" = 1.50, Cappuccino = 3.00, "Latte Macchiato" = 3.50 }

[[machines]]
id = "machine-2"
name = "Coffee Machine 2"
coffee_types = ["Espresso", "Cappuccino"]
prices = { Espresso = 2.75, Cappuccino = 3.25 }

[[machines]]
id = "machine-3"
name = "Coffee Machine 3"
coffee_types = ["Cafe Creme", "Latte Macchiato"]
prices = { "Cafe Creme" = 1.75, "Latte Macchiato" = 3.75 }
```

Machine IDs must be unique and stable: they keep settings attached to a machine if its list is renamed through the API. The configured name is used when creating a machine's list. Removing a machine from the configuration deletes its list and tallies. When an old database without machine IDs is opened, it is reset to the new schema and its existing tallies are deleted.

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/users` | List user profiles (without email addresses) |
| POST | `/api/users` | Create a profile with `name` and `email` |
| GET | `/api/lists` | Get lists with per-machine coffee types, prices, counts, and user attribution |
| PUT | `/api/lists/{id}` | Rename a list |
| POST | `/api/lists/{id}/coffees/{type}/increment` | Add tally (+1); JSON body: `{"user_id": 1}` |
| POST | `/api/lists/{id}/coffees/{type}/decrement` | Undo that user's oldest matching tally |
| POST | `/api/lists/{id}/reset` | Reset list (with export first) |
| GET | `/api/lists/{id}/export.csv` | Export as CSV |
| GET | `/health` | Health check |

## Database Schema

### Lists Table

```sql
CREATE TABLE lists (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL,
    machine_key TEXT UNIQUE NOT NULL
);
```

### Tally Events Table

```sql
CREATE TABLE tally_events (
    id INTEGER PRIMARY KEY,
    list_id INTEGER REFERENCES lists(id),
    user_id INTEGER REFERENCES users(id),
    coffee_type TEXT NOT NULL,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

The `users` table stores a unique email and display name. Counts are derived from the events table rather than stored directly. This enables:
- Accurate history tracking
- Per-user attribution and undo operations
- Auditing and reporting (CSV exports include the user name)

## Design Decisions

### Why SQLite?
- Simple and self-contained
- No database server required
- Good enough for local coffee counting workloads
- WAL mode allows concurrent reads/writes for multiple devices

### Why REST over WebSocket/SSE?
- Simplicity: fewer moving parts
- Works with proxy/load balancer configurations
- Easy to debug and test
- Client polls every 5 seconds, which is sufficient for this use case

### Why Events-based counting?
- History tracking built-in
- Reliable undo (delete oldest event first)
- Easy to audit "who drank what when"

### Mobile-first Design
- Large touch targets (48px minimum)
- Touch-friendly buttons
- Responsive layout that stacks on narrow screens
- Dark mode support out of the box

## Deployment Notes

### Port Configuration
The app runs on port 8000 by default. You can change this in `config.toml` or via environment variables when running with uvicorn.

### Reverse Proxy (nginx/caddy)
Place a simple reverse proxy in front for production:

```nginx
server {
    listen 80;
    server_name coffee.office.local;

    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

### Production Considerations
- Use a proper secrets manager for sensitive data (not applicable here)
- Add rate limiting if public access is needed
- Consider adding authentication if multiple offices share the app
- Monitor disk space if tracking many coffee events over long periods

## Troubleshooting

### Database corrupted?
Delete `.coffee.db` and restart - the database will be recreated fresh.

### Wrong counts showing?
This means there are old events for deleted lists. Export what you need, reset the list, or clear all events with a raw SQL DELETE.

### CORS errors when testing?
The app doesn't serve `/api/...` endpoints from the frontend by default. Instead, it serves just `index.html` which talks to itself via same-origin requests. This is secure and simple.

## License

MIT License - feel free to use this at your office!

---

**Enjoy your coffee!** ☕
