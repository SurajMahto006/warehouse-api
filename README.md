# Warehouse Management System (WMS) — Backend REST API

A production-ready, database-backed REST API for an automated Warehouse Management System built with **Python 3.10+**, **Django 5.1+**, and **Django REST Framework (DRF)**.

The API manages a fixed 5×5 warehouse grid, tracks active pallet inventory and operational audit logs, models autonomous shuttle telemetry, provides historical occupancy snapshots, and enforces role-based access control (RBAC).

---

## 1. Architecture & Applications

The backend is modularized into three Django apps:

- **`core/`**: Central project settings, WSGI/ASGI application hooks, URL routing, WhiteNoise static file handling, and database configuration.
- **`accounts/`**: Custom `User` model with role choices (`admin`, `technician`, `auditor`), Token-based authentication, user provisioning endpoints, and RBAC permission classes (`IsAdminUserRole`, `IsAdminOrTechnician`, `IsAdminOrAuditorOrTechnician`).
- **`warehouse/`**: Warehouse domain models (`Location`, `Pallet`, `Shuttle`, `OperationRecord`, `OccupancySnapshot`), serializers, read-only and operational API endpoints, deterministic seeding commands, and validation services.

---

## 2. Requirements & Environment Setup

### Prerequisites
- **Python**: `3.10` or higher (tested on Python 3.11 / 3.12)
- **Virtual Environment Tool**: `venv` (standard library)
- **Database**: SQLite (default local) or PostgreSQL (production)

### Setup Instructions

1. **Navigate to the repository root**:
   ```bash
   cd warehouse-api
   ```

2. **Create and activate a virtual environment**:
   ```bash
   # On Windows (PowerShell)
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1

   # On Linux/macOS
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. **Install dependencies**:
   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

---

## 3. Environment Variables Configuration

Copy `.env.example` to create `.env`:
```bash
cp .env.example .env
```

| Variable | Description | Default |
| :--- | :--- | :--- |
| `SECRET_KEY` | Django cryptographic signing key | `django-insecure-development-key-change-in-production` |
| `DEBUG` | Enable/disable debug mode (`True` or `False`) | `True` |
| `ALLOWED_HOSTS` | Comma-separated list of allowed hostnames | `localhost,127.0.0.1` |
| `SQLITE_PATH` | Optional custom file path for SQLite database | `db.sqlite3` |
| `DATABASE_URL` | PostgreSQL connection URL (e.g. for Render, Neon, Supabase) | *(None; uses SQLite if unset)* |
| `CORS_ALLOWED_ORIGINS` | Comma-separated allowed frontend origins | `http://localhost:5173,http://127.0.0.1:5173` |
| `EVAL_ADMIN_USERNAME` | Username for Admin user provisioning | `admin` |
| `EVAL_ADMIN_PASSWORD` | Password for Admin user (min 12 chars, no whitespace) | *(Must be supplied via env)* |
| `EVAL_TECHNICIAN_USERNAME` | Username for Technician user provisioning | `technician` |
| `EVAL_TECHNICIAN_PASSWORD` | Password for Technician user (min 12 chars, no whitespace) | *(Must be supplied via env)* |
| `EVAL_AUDITOR_USERNAME` | Username for Auditor user provisioning | `auditor` |
| `EVAL_AUDITOR_PASSWORD` | Password for Auditor user (min 12 chars, no whitespace) | *(Must be supplied via env)* |

---

## 4. Database Migrations & Seeding Commands

### 1. Apply Migrations
```bash
python manage.py migrate --noinput
```

### 2. Seed Warehouse Structure & 7-Day Demo Snapshots
Initializes all 25 locations (`A1`–`E5`), designates `A1` as the Transfer Point, provisions the default shuttle (`SHUTTLE-01`), and creates 7 deterministic historical occupancy snapshots:
```bash
python manage.py seed_warehouse
```
*(Idempotent: safe to run multiple times without duplicating locations or snapshots).*

### 3. Provision Evaluation / Test Users
Idempotently provisions `admin`, `technician`, and `auditor` accounts with compliant passwords read securely from environment variables:
```bash
$env:EVAL_ADMIN_PASSWORD="YourSecurePassword123!"
$env:EVAL_TECHNICIAN_PASSWORD="YourSecurePassword123!"
$env:EVAL_AUDITOR_PASSWORD="YourSecurePassword123!"

python manage.py setup_e2e_users
```
*(Complexity rule: 12–128 characters, zero whitespace characters).*

---

## 5. Local Server Execution

### Development Server
```bash
python manage.py runserver 127.0.0.1:8000 --noreload
```

### Production WSGI (Gunicorn)
```bash
gunicorn core.wsgi:application --bind 0.0.0.0:8000 --workers 3
```

---

## 6. API Endpoint Reference

### Authentication & Users
| Method | Endpoint | Allowed Roles | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/login/` | Any | Authenticate username & password, returns DRF auth token and user profile. |
| `GET` | `/api/auth/me/` | Authenticated | Return profile of the currently authenticated user. |
| `POST` | `/api/auth/logout/` | Authenticated | Invalidate and delete current auth token. |
| `GET` | `/api/accounts/users/` | Admin | List all registered users (id, username, email, role, date joined). |
| `POST` | `/api/accounts/users/` | Admin | Provision a new user with role assignment and validation. |

### Warehouse Read APIs
| Method | Endpoint | Allowed Roles | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/warehouse/overview/` | All Authenticated | Warehouse capacity metrics (total 25, storage 24, occupied, free, utilization %). |
| `GET` | `/api/warehouse/locations/` | All Authenticated | Full 25-cell grid data including A1 transfer designation and active pallet details. |
| `GET` | `/api/warehouse/pallets/` | All Authenticated | List all active pallets currently stored in warehouse bays. |
| `GET` | `/api/warehouse/shuttle/` | All Authenticated | Live coordinates, operational mode (`IDLE`, `MOVING`), and battery level. |

### Warehouse Operations (Load / Unload)
| Method | Endpoint | Allowed Roles | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/warehouse/load/` | Admin, Technician | Load pallet into an available storage location (rejects A1 and occupied bays). Creates `OperationRecord` (LOAD). Auditor receives 403. |
| `POST` | `/api/warehouse/unload/` | Admin, Technician | Unload pallet, transfer out via A1, mark inactive, record completion time and `OperationRecord` (UNLOAD). Auditor receives 403. |

### Analytics & Historical Occupancy
| Method | Endpoint | Allowed Roles | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/warehouse/analytics/history/` | All Authenticated | Return 7 daily occupancy snapshots ordered chronologically with `is_sample` flag. |

---

## 7. Automated Test Suite

The backend contains a test suite of 67 unit and integration tests covering user models, authentication, role permissions, warehouse read endpoints, load/unload operations, seeding idempotency, and history serializers.

Run the test suite:
```bash
python manage.py test accounts warehouse
```
**Results**: `67 passed in ~40-48 seconds (OK)`.

---

## 8. Persistent Database Configuration for Production

When deploying to hosted cloud providers (e.g. Render, Railway, Koyeb):
1. **Never rely on ephemeral filesystems** for SQLite in production (container restarts will reset data).
2. Provision a managed **PostgreSQL database** (e.g., via **Neon** or **Render PostgreSQL**).
3. Set the `DATABASE_URL` environment variable:
   ```bash
   DATABASE_URL=postgresql://<user>:<password>@<host>:5432/<dbname>
   ```
4. Set `DEBUG=False` and supply a secure `SECRET_KEY`.
5. Configure `ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS` to include your production frontend domain.
6. Run migrations and the seed command during the deployment build step:
   ```bash
   python manage.py migrate --noinput && python manage.py seed_warehouse
   ```
