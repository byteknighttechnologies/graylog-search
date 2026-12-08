# CSR Graylog Search Portal

A lightweight, self-hosted web portal built with **FastAPI** and **SQLite** that enables Customer Support Representatives (CSRs) to query Graylog subscriber DHCP/GPON logs, detect walled-garden/suspended IP assignments in real time, and generate diagnostic PDF and CSV reports—without exposing direct Graylog administrative access.

---

## Features

- **Role-Based Access Control (RBAC):** Session-authenticated portal with **Admin** and **CSR** roles backed by PBKDF2-HMAC-SHA256 password hashing in SQLite (`/app/data/users.db`).
- **Stream-Scoped Graylog Query Engine:** Queries `/api/search/universal/absolute` with UTC timestamp bounds, optional stream/index filtering, and server-side pagination (`100`, `200`, or `500` events per page).
- **Dynamic Suspended IP Pool Detection:** Automatically flags log events and highlights subscriber banners when IPv4 addresses fall within admin-configured CIDR ranges (persisted in SQLite; supports single or comma-separated subnets).
- **Full-Dataset CSV Export:** Batch-fetches up to `10,000` matching events (`/api/export`) and exports timestamped CSV files with `ACTIVE` / `SUSPENDED` status tags.
- **Automated Diagnostic PDF Reports:** Generates printable diagnostic reports featuring:
  - Automated root-cause classification (Active Pool, Account Suspended, Suspension Transition, or Rapid DHCP Lease Cycling)
  - DHCP lease cycle hold-time analysis and longest log-silence gap detection
  - Hourly UTC event distribution bar chart
  - Optional Ticket/Case #, Account #, and CSR agent notes

---

## Tech Stack

- **Backend:** Python 3.11, FastAPI, Uvicorn, HTTPX, Starlette Sessions
- **Database:** SQLite3 (persisted via Docker volume `./data:/app/data`)
- **Frontend:** Vanilla HTML5, CSS3, and JavaScript (zero external CDN dependencies)
- **Containerization:** Docker & Docker Compose

---

## Project Structure

```text
csr-graylog-search/
├── main.py              # FastAPI backend, SQLite auth/settings, Graylog API client
├── static/
│   └── index.html       # Single-page CSR & Admin web interface
├── Dockerfile           # Python 3.11-slim container image
├── docker-compose.yml   # Service definition & persistent volume mount
├── requirements.txt     # Python dependencies
├── .env.example         # Environment variable template
└── LICENSE              # MIT License
```

---

## Quick Start & Deployment

### 1. Clone the Repository
```bash
git clone [https://github.com/byteknighttechnologies/graylog-search.git](https://github.com/byteknighttechnologies/graylog-search.git)
cd graylog-search
```

### 2. Configure Environment Variables
```bash
cp .env.example .env
```

Edit `.env` with your Graylog API credentials and initial admin login:

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `GRAYLOG_URL` | Yes | — | Base URL of your Graylog server (e.g. `[https://graylog.example.com](https://graylog.example.com)`) |
| `GRAYLOG_TOKEN` | Yes | — | Graylog API access token with read permissions |
| `GRAYLOG_STREAM_ID` | No | `""` | Restrict searches to a specific Graylog Stream ID |
| `GRAYLOG_INDEX` | No | `""` | Restrict searches to a specific Elasticsearch/OpenSearch index prefix |
| `ADMIN_USER` | No | `admin` | Initial administrator username created on first boot |
| `ADMIN_PASS` | No | `admin123` | Initial administrator password created on first boot |
| `SECRET_KEY` | Yes | — | Random secret string used to sign session cookies |
| `DEFAULT_SUSPENDED_POOL` | No | `10.250.0.0/16` | Initial IPv4 CIDR pool seeded into SQLite on first boot |

### 3. Build and Start the Container
```bash
sudo docker compose up -d --build
```

The portal will be available at **`http://<host-ip>:8085`**.

---

## Administration

1. Sign in with your **Admin** account.
2. Click **Manage Users** in the top-right header to open **Admin Settings & CSR Accounts**.
3. **Configure Suspended Pool:** Enter one or more IPv4 CIDR blocks (e.g., `10.250.0.0/16` or `10.250.0.0/16, 172.16.50.0/24`) and click **Save Pool**. Changes validate via Python's `ipaddress` module and take effect immediately across all sessions.
4. **Manage Accounts:** Create or remove `CSR` and `Admin` user accounts.

---

---

## Scaling: Multiple Graylog Streams or Instances

By default, a single deployment targets one Graylog server (`GRAYLOG_URL`) and one optional stream (`GRAYLOG_STREAM_ID`). Depending on your infrastructure, choose one of the three patterns below to cover multiple streams or Graylog instances:

### Option A: Query Multiple Streams on the Same Graylog Server (Zero Code Changes)
- Leave `GRAYLOG_STREAM_ID` blank (`GRAYLOG_STREAM_ID=`) in `.env` and omit `GRAYLOG_INDEX` (or use a comma-separated index prefix if supported by your Graylog/OpenSearch setup).
- The portal will search across all streams accessible to `GRAYLOG_TOKEN`.

### Option B: Run Isolated Portal Containers per Stream or Graylog Server (Zero Code Changes)
Deploy separate Compose projects with distinct environment files, SQLite volumes, and host ports:

1. Create a second deployment directory (e.g. `csr-graylog-instance2/`) with its own `.env` pointing to the second `GRAYLOG_URL` / `GRAYLOG_TOKEN` / `GRAYLOG_STREAM_ID`.
2. Update `docker-compose.yml` in the second directory with a unique `container_name`, local `./data` mount, and host port:
```yaml
services:
  csr-graylog-gui-2:
    build: .
    container_name: csr_graylog_gui_2
    restart: unless-stopped
    env_file: .env
    volumes:
      - ./data:/app/data
    ports:
      - "8086:8080"
```
3. Start the second stack with `sudo docker compose up -d --build`.

### Option C: Add Multi-Stream / Multi-Instance Selector Support to the App
To let CSRs switch between multiple Graylog servers or streams from a single UI dropdown:

1. **Backend (`main.py`):**
   - Replace the single `GRAYLOG_URL` / `GRAYLOG_TOKEN` / `GRAYLOG_STREAM_ID` env vars with a JSON-encoded `GRAYLOG_SOURCES` variable (or a SQLite `sources` table managed via `/api/sources`), storing `id`, `name`, `url`, `token`, `stream_id`, and `index` per target.
   - Add an authenticated `GET /api/sources` endpoint returning source `id` and `name` labels (never exposing API tokens to the browser).
   - Accept a `source_id` query parameter on `/api/search` and `/api/export` so `query_graylog()` routes each request to the matching Graylog base URL, token, and stream filter.
2. **Frontend (`static/index.html`):**
   - Add a **Log Source / Stream** `<select>` dropdown to `#searchForm`, populated from `GET /api/sources` on login, and pass `source_id` in `/api/search` and `/api/export` requests.

---

## License

This project is licensed under the [MIT License](LICENSE).
