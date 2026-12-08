# CSR Graylog Search Portal

Internal Customer Support (CSR) web portal for querying Graylog subscriber DHCP/GPON logs, detecting suspended accounts (admin-configurable CIDR pool, default 10.250.0.0/16), and generating diagnostic PDF/CSV reports.

## Features
- Role-based authentication (Admin / CSR) backed by SQLite (data/users.db)
- Single-stream Graylog query engine (/api/search/universal/absolute) with pagination
- Full-dataset batch export (/api/export, up to 10,000 events)
- Automatic suspended subscriber detection (admin-configurable CIDR pool, default 10.250.0.0/16 walled-garden pool)
- Automated diagnostic PDF report generator with DHCP lease cycle hold-time analysis and hourly UTC event charts

## Deployment
1. Copy .env.example to .env and configure GRAYLOG_URL, GRAYLOG_TOKEN, GRAYLOG_STREAM_ID, ADMIN_USER, ADMIN_PASS, and SECRET_KEY.
2. Start the stack:

    docker compose up -d --build

3. Access the web UI at http://<host-ip>:8085.
