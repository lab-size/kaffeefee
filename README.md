# kaffeefee
Coffee tally list app for coworkers
# Kaffeeliste - Coffee Tally List ☕

A simple web app to replace the paper tally sheet next to the coffee machine. People tap a button to add a tally mark for each coffee they drink.

## Features

- **5 independent lists** - Track tallies for different teams, periods, or people
- **4 coffee types** - Espresso, Café Crème, Cappuccino, Latte Macchiato (configurable)
- **One-tap increments** - Large touch targets for mobile/tablet use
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

### Coffee Types

```toml
[coffee_types]
names = ["Espresso", "Cafe Creme", "Cappuccino", "Latte Macchiato"]
```

### Default List Name

```toml
[default_list]
name = "My Office"
```

### Coffee Prices (optional)

Set to empty string to disable pricing:

```toml
[prices]
Espresso = 2.50
Cafe Creme = 1.50
Cappuccino = 3.00
Latte Macchiato = 3.50
```

### Add More Lists

```toml
[[list]]
name = "Alice's Team"
[[list]]
name = "Bob's Team"
# ... etc
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/lists` | Get all lists with counts |
| PUT | `/api/lists/{id}` | Rename a list |
| POST | `/api/lists/{id}/coffees/{type}/increment` | Add tally (+1) |
| POST | `/api/lists/{id}/coffees/{type}/decrement` | Remove tally (-1) |
| POST | `/api/lists/{id}/reset` | Reset list (with export first) |
| GET | `/api/lists/{id}/export.csv` | Export as CSV |
| GET | `/health` | Health check |

## Database Schema

### Lists Table

```sql
CREATE TABLE lists (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL
);
```

### Tally Events Table

```sql
CREATE TABLE tally_events (
    id INTEGER PRIMARY KEY,
    list_id INTEGER REFERENCES lists(id),
    coffee_type TEXT NOT NULL,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

Counts are derived from the events table rather than stored directly. This enables:
- Accurate history tracking
- Reliable undo operations (FIFO deletion)
- Easy auditing and reporting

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
