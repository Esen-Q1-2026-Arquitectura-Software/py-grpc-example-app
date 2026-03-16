# gRPC E-Commerce — Real-Time Microservices Showcase

A minimal, production-shaped e-commerce backend that demonstrates all **four gRPC communication patterns** through a FastAPI gateway, four pure-gRPC Python microservices, a MySQL database, and a static frontend — all wired together with Docker Compose.

---

## Architecture

```
Browser  ──HTTP/REST──►  be_gateway (FastAPI :8000)
                              │
              ┌───────────────┼────────────────┬──────────────────┐
              │ gRPC Unary    │ gRPC Unary     │ gRPC Unary       │ gRPC Server Stream
              ▼               ▼                ▼                  ▼
       be_product        be_order        be_inventory       be_analytics
        (:50051)          (:50052)         (:50053)           (:50054)
              │               │                │                  │
              └───────────────┴────────────────┴──────────────────┘
                                        │
                                  MySQL (:3306)
                          products / orders / inventory
                               / analytics_events
```

---

## The Four gRPC Patterns

| # | Pattern | Where |
|---|---------|-------|
| 1 | **Unary** — request → response | Every CRUD call (get, list, create) |
| 2 | **Server Streaming** — one request → stream of responses | `AnalyticsService.WatchDashboard` → SSE live dashboard |
| 3 | **Client Streaming** — stream of requests → one response | `ProductService.BulkCreateProducts` |
| 4 | **Bidirectional Streaming** — stream ↔ stream | `AnalyticsService.TrackOrders` |

---

## Project Structure

```
.
├── proto/                   # Shared .proto contracts
│   ├── product.proto
│   ├── order.proto
│   ├── inventory.proto
│   ├── analytics.proto
│   └── compile.sh           # Local proto compilation helper
│
├── fe/                      # Frontend (nginx + vanilla HTML/JS)
│   ├── index.html
│   ├── nginx.conf
│   └── Dockerfile
│
├── be_gateway/              # FastAPI API Gateway (:8000)
│   ├── main.py
│   ├── clients/
│   │   ├── product_client.py
│   │   ├── order_client.py
│   │   ├── inventory_client.py
│   │   └── analytics_client.py
│   ├── requirements.txt
│   └── Dockerfile
│
├── be_product/              # ProductService  gRPC (:50051)
│   ├── server.py
│   ├── requirements.txt
│   └── Dockerfile
│
├── be_order/                # OrderService    gRPC (:50052)
│   ├── server.py
│   ├── requirements.txt
│   └── Dockerfile
│
├── be_inventory/            # InventoryService gRPC (:50053)
│   ├── server.py
│   ├── requirements.txt
│   └── Dockerfile
│
├── be_analytics/            # AnalyticsService gRPC (:50054)
│   ├── server.py
│   ├── requirements.txt
│   └── Dockerfile
│
├── db/
│   └── init.sql             # Schema + seed data
│
└── compose.yml              # Full stack
```

---

## Running with Docker (full stack)

**Prerequisites:** Docker Desktop running.

```bash
# Build and start everything
docker compose up --build

# Or detached
docker compose up --build -d
```

| URL | What |
|-----|------|
| `http://localhost` | Frontend dashboard |
| `http://localhost:8000/docs` | FastAPI auto-docs (OpenAPI) |
| `localhost:3306` | MySQL (user `ecom`, password `ecom`, db `ecommerce`) |

```bash
# Stop everything
docker compose down

# Stop and wipe the database volume
docker compose down -v
```

---

## Running Locally (DB in Docker only)

This is the recommended setup for development — run MySQL in Docker, compile protos once, then start each service in its own terminal.

### 1 — Start only MySQL

```bash
docker compose up mysql -d
```

Wait for it to be healthy (about 15 s):

```bash
docker compose ps mysql   # Status should show "(healthy)"
```

### 2 — Create and activate a virtual environment

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate
```

### 3 — Install all dependencies

```bash
pip install grpcio grpcio-tools protobuf sqlalchemy pymysql cryptography \
            fastapi "uvicorn[standard]" sse-starlette httpx
```

### 4 — Compile the proto files

```bash
# From the repo root — writes stubs to proto/generated/
bash proto/compile.sh
```

Then copy the generated stubs into each service so they can be imported as a local `generated` package:

```powershell
# Windows PowerShell
$dirs = "be_gateway","be_product","be_order","be_inventory","be_analytics"
foreach ($d in $dirs) { Copy-Item -Recurse -Force proto/generated $d/generated }
```

```bash
# macOS / Linux / Git Bash
for d in be_gateway be_product be_order be_inventory be_analytics; do
  cp -r proto/generated $d/generated
done
```

### 5 — Set the DATABASE_URL environment variable

```powershell
# Windows PowerShell
$env:DATABASE_URL = "mysql+pymysql://ecom:ecom@localhost:3306/ecommerce"
```

```bash
# macOS / Linux / Git Bash
export DATABASE_URL="mysql+pymysql://ecom:ecom@localhost:3306/ecommerce"
```

### 6 — Start each service in a separate terminal

> All terminals must have the venv activated and `DATABASE_URL` set.

**Terminal 1 — Product service**
```bash
cd be_product
python server.py
# Listening on :50051
```

**Terminal 2 — Order service**
```bash
cd be_order
python server.py
# Listening on :50052
```

**Terminal 3 — Inventory service**
```bash
cd be_inventory
python server.py
# Listening on :50053
```

**Terminal 4 — Analytics service**
```bash
cd be_analytics
python server.py
# Listening on :50054
```

**Terminal 5 — API Gateway**
```powershell
# Windows PowerShell
$env:PRODUCT_HOST="localhost:50051"
$env:ORDER_HOST="localhost:50052"
$env:INVENTORY_HOST="localhost:50053"
$env:ANALYTICS_HOST="localhost:50054"
```
```bash
# macOS / Linux / Git Bash
export PRODUCT_HOST=localhost:50051
export ORDER_HOST=localhost:50052
export INVENTORY_HOST=localhost:50053
export ANALYTICS_HOST=localhost:50054
```
```bash
cd be_gateway
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

**Terminal 6 — Frontend (optional)**
```bash
# Option A: open fe/index.html directly in your browser — works out of the box
# Option B: run only the frontend container
docker compose up fe -d
```

The API will be at `http://localhost:8000` and the OpenAPI docs at `http://localhost:8000/docs`.

---

## API Reference

### Products

| Method | Path | Body | gRPC pattern |
|--------|------|------|--------------|
| `GET` | `/products` | — | Unary |
| `GET` | `/products/{id}` | — | Unary |
| `POST` | `/products` | `{name, price, stock}` | Unary |
| `POST` | `/products/bulk` | `{products: [{name, price, stock}, ...]}` | Client Streaming |

### Orders

| Method | Path | Body | gRPC pattern |
|--------|------|------|--------------|
| `GET` | `/orders` | — | Unary |
| `GET` | `/orders/{id}` | — | Unary |
| `POST` | `/orders` | `{product_id, quantity}` | Unary |

### Inventory

| Method | Path | Body | gRPC pattern |
|--------|------|------|--------------|
| `GET` | `/inventory` | — | Unary |
| `GET` | `/inventory/{product_id}` | — | Unary |
| `PUT` | `/inventory/{product_id}` | `{stock}` | Unary |

### Live Dashboard & Benchmark

| Method | Path | Description | gRPC pattern |
|--------|------|-------------|--------------|
| `GET` | `/stream/dashboard` | SSE stream of live analytics events | Server Streaming |
| `GET` | `/benchmark?n=20` | Avg latency: gRPC vs REST over N calls | — |

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | Vanilla HTML/CSS/JS, served by nginx |
| API Gateway | FastAPI + `grpc.aio` (async gRPC) + `sse-starlette` |
| HTTP client | `httpx` (benchmark endpoint) |
| Microservices | Pure Python + `grpcio` (thread-pool gRPC server, no HTTP layer) |
| Database ORM | SQLAlchemy 2.0 + PyMySQL |
| Database | MySQL 8.0 |
| Containerisation | Docker Compose (build context: repo root) |
| Proto compiler | `grpcio-tools` (runs at Docker build time, not committed) |

---

## Database Schema

```sql
products         (id, name, price, stock)
orders           (id, product_id, quantity, total, status, created_at)
inventory        (id, product_id, product_name, stock, reserved)
analytics_events (id, event_type, payload, timestamp, created_at)
```

Seed data (5 products + matching inventory rows) is loaded automatically from `db/init.sql` on first MySQL boot.

---

## Notes

- **Proto stubs are compiled at build time** — no generated files are committed to the repo.
- **DB retry loop** — every service retries the DB connection up to 30 times (2 s apart), so Docker startup order is handled gracefully.
- **Analytics heartbeat** — the analytics service writes a heartbeat event every 5 s so the live dashboard always streams data even with no user activity.
- **CORS** — the gateway allows all origins so the frontend can reach it from any port during local development.
