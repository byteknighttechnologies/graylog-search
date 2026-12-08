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

## License

This project is licensed under the [MIT License](LICENSE).
