# Momentum Logistics ERP 2.0 - Django Backend

Modular monolith backend for Momentum Logistics ERP 2.0.

## Architecture Highlights
- **Framework**: Django 5.x + Django REST Framework.
- **Database**: PostgreSQL (Local PostgreSQL 17 for local development & rapid testing; Supabase Session Pooler for staging/cloud deployments).
- **Authentication**: Supabase Auth (JWT verified via JWKS endpoint with optional HS256 secret fallback).
- **Audit Logging**: PostgreSQL trigger reading `current_setting('app.user_id', true)`, set automatically by `SetAppUserIdMiddleware` on write transactions.
- **Permissions & Scoping**: In-application role resolution (`can()`) and multi-tenant scoping (`scope_queryset()`), replacing RLS.
- **Workflow Control**: Explicit service functions enforcing state transitions via `core/state_machine.py`.
- **Background Tasks**: Celery with Redis (Upstash TLS connection).

---

## Getting Started & Local Setup

### 1. Prerequisites
- Python 3.13
- Virtual environment at `backend/.venv`
- Local PostgreSQL 17+ running on `localhost:5432` with database `momentum_dev`

### 2. Configure Environment Variables
Copy `.env.example` to `.env`:
```powershell
cp .env.example .env
```
Fill in the values in `backend/.env`:
- `DATABASE_URL`:
  - **Local PostgreSQL (Recommended for dev & testing)**: `postgresql://postgres:<PASSWORD>@localhost:5432/momentum_dev`
    *(Note: `sslmode=require` is automatically omitted when connecting to `localhost` or `127.0.0.1`).*
  - **Remote Supabase (Staging/Production)**: `postgresql://postgres.<REF>:<PASSWORD>@<POOLER_HOST>:5432/postgres?sslmode=require`
- `SUPABASE_URL`: `https://<REF>.supabase.co`
- `SUPABASE_SERVICE_ROLE_KEY`: Secret key from Supabase Dashboard > Project Settings > API
- `REDIS_URL`: Upstash Redis TLS connection string (`rediss://...`)
- Ingest and bridge keys.

### 3. Apply Migrations
Ensure PostgreSQL has the `btree_gist` extension (auto-created by migration `platform.0002_audit_trigger`):
```powershell
backend\.venv\Scripts\python manage.py migrate
```

### 4. Seed Initial Data & Local Business Administrator
Run the management commands to initialize your company setup:
```powershell
# 1. Create Local Administrator Profile (linked to your Supabase Auth user)
backend\.venv\Scripts\python manage.py create_local_admin --auth-user-id <SUPABASE_AUTH_UUID> --email <EMAIL> --full-name "<FULL_NAME>" --company-code <COMPANY_CODE>

# 2. Initialize Core Number Sequences for Branch (trips, jobs, fuel, expenses, advances, maintenance, etc.)
backend\.venv\Scripts\python manage.py setup_number_sequences --company-code <COMPANY_CODE> --branch-code <BRANCH_CODE>

# 3. Initialize Standard Expense Categories (TOLL, MEAL, LOAD, UNLD, WASH, TYRE, REPR, MISC)
backend\.venv\Scripts\python manage.py setup_expense_categories --company-code <COMPANY_CODE>
```

### 5. Running the Development Server
```powershell
backend\.venv\Scripts\python manage.py runserver
```
- API Health check: `http://localhost:8000/api/v1/health/`
- OpenAPI Swagger UI: `http://localhost:8000/api/docs/`
- OpenAPI Schema: `http://localhost:8000/api/schema/`
- Django Admin: `http://localhost:8000/admin/`

### 6. Running Tests & Quality Checks
Tests run against Django's normal test database (`test_momentum_dev`) on local PostgreSQL in seconds:
```powershell
# Run the full test suite with database reuse
backend\.venv\Scripts\pytest --reuse-db -q --tb=short

# Run a specific app's tests
backend\.venv\Scripts\pytest apps/costs --reuse-db -q --tb=short

# Code formatting and linting
backend\.venv\Scripts\ruff check .
backend\.venv\Scripts\ruff format --check .
backend\.venv\Scripts\python manage.py spectacular --validate --file schema.yml
```

> **Testing Best Practice**: In test classes, create shared reference data once with `setUpTestData` (or class-scoped fixtures) rather than recreating them per test case to maintain sub-second execution speeds.

---

## Login History Tracking
Login events are tracked through Supabase Auth session identifiers:
- **Successful Logins**: Recorded in the `login_history` table the first time a new Supabase `session_id` is encountered in a valid JWT payload. Django uses an atomic Redis/in-memory cache flag (`seen_session:<session_id>`) to ensure zero duplicate database writes for ongoing requests within that session.
- **Failed Logins**: Authentication attempts (e.g. invalid passwords, expired links, rate limits) occur entirely inside Supabase Auth infrastructure and are not recorded in Django. For security audit logs of failed attempts, consult the Supabase Project Dashboard Auth Logs.

---

## Connecting a Real Provider (Integration Engine)

Connecting an external GPS tracker, fuel sensor, or Oracle ERP provider in production requires **only a JSON configuration file and environment variables**. Zero code changes and zero database migrations are needed.

Configurations reside in `backend/integration_configs/<company_code>/` (or the folder pointed to by `INTEGRATION_CONFIG_DIR`):
- `<company_code>/tracker.json`
- `<company_code>/fuel.json`
- `<company_code>/oracle.json`

Missing configuration files automatically disable that integration for the company.

### 1. Security & Zero Secrets in Configs
Configuration files contain **only the names** of environment variables containing secrets, never literal secrets or keys:
```json
{
  "inbound_auth": {
    "type": "api_key_header",
    "header_name": "X-API-Key",
    "secret_env": "TRACKER_API_KEY",
    "signature_header": "X-Signature",
    "signature_secret_env": "TRACKER_HMAC_SECRET"
  }
}
```

### 2. Supported Authentication Types

#### Inbound Authentication (Webhooks & Bridges)
- **API Key Header + Optional HMAC-SHA256**:
  ```json
  "inbound_auth": {
    "type": "api_key_header",
    "header_name": "X-Tracker-Key",
    "secret_env": "TRACKER_KEY",
    "signature_header": "X-HMAC-SHA256",
    "signature_secret_env": "TRACKER_SECRET",
    "ip_allowlist": ["195.120.0.0/16", "203.0.113.5"]
  }
  ```

#### Outbound Authentication (Polling & Pushing)
- **None**:
  `"outbound_auth": { "type": "none" }`
- **API Key Header**:
  `"outbound_auth": { "type": "api_key_header", "header_name": "X-Provider-Key", "key_env": "PROVIDER_KEY" }`
- **Bearer Token**:
  `"outbound_auth": { "type": "bearer", "token_env": "PROVIDER_BEARER_TOKEN" }`
- **HTTP Basic Auth**:
  `"outbound_auth": { "type": "basic", "username_env": "PROVIDER_USER", "password_env": "PROVIDER_PASS" }`
- **OAuth2 Client Credentials** (tokens automatically cached in memory until expiry):
  ```json
  "outbound_auth": {
    "type": "oauth2_client_credentials",
    "token_url": "https://identity.oraclecloud.com/oauth2/v1/token",
    "client_id_env": "ORACLE_CLIENT_ID",
    "client_secret_env": "ORACLE_CLIENT_SECRET",
    "scope": "urn:opc:resource"
  }
  ```

### 3. Full Example Configurations

#### A. GPS Tracker Push (`<company_code>/tracker.json`)
```json
{
  "system": "tracker",
  "enabled": true,
  "mode": "push",
  "inbound_auth": {
    "type": "api_key_header",
    "header_name": "X-Tracker-API-Key",
    "secret_env": "TRACKER_API_KEY",
    "signature_header": "X-Tracker-Signature",
    "signature_secret_env": "TRACKER_HMAC_SECRET"
  },
  "mapping": {
    "records_path": "data.points",
    "fields": {
      "device_id": { "path": "imei", "required": true },
      "recorded_at": { "path": "timestamp", "transform": "datetime", "format": "iso", "timezone": "Asia/Dubai", "required": true },
      "latitude": { "path": "coords.lat", "transform": "to_decimal", "required": true },
      "longitude": { "path": "coords.lng", "transform": "to_decimal", "required": true },
      "speed_kmh": { "path": "speed", "transform": "to_decimal" },
      "ignition_on": { "path": "attributes.ignition", "transform": "to_bool", "true_values": [true, "1", "true"] },
      "engine_status": { "path": "status", "default": "running" },
      "movement_status": { "path": "motion", "default": "moving" }
    }
  }
}
```

#### B. Fuel Sensor Pull (`<company_code>/fuel.json`)
```json
{
  "system": "fuel",
  "enabled": true,
  "mode": "pull",
  "pull_url": "https://api.fuelsensor.com/v2/readings",
  "pull_interval_minutes": 10,
  "next_page_path": "pagination.next_url",
  "outbound_auth": {
    "type": "bearer",
    "token_env": "FUEL_SENSOR_API_TOKEN"
  },
  "mapping": {
    "records_path": "items",
    "fields": {
      "vehicle_id": { "path": "vehicle_uuid", "required": true },
      "reading_type": { "path": "sensor_type", "required": true },
      "recorded_at": { "path": "epoch_time", "transform": "datetime", "format": "epoch_s", "required": true },
      "litres": { "path": "volume_litres", "transform": "to_decimal", "required": true },
      "battery_level_pct": { "path": "battery_pct", "transform": "to_int" }
    }
  }
}
```

#### C. Oracle ERP Financial Outbound Push (`<company_code>/oracle.json`)
```json
{
  "system": "oracle",
  "enabled": true,
  "mode": "push",
  "push_url": "https://oracle-erp.example.com/fscmRestApi/resources/11.13.18.05/standardJournalEntries",
  "push_interval_minutes": 15,
  "outbound_auth": {
    "type": "oauth2_client_credentials",
    "token_url": "https://identity.oraclecloud.com/oauth2/v1/token",
    "client_id_env": "ORACLE_CLIENT_ID",
    "client_secret_env": "ORACLE_CLIENT_SECRET"
  },
  "template": {
    "template": "{\"BatchName\": \"{{posting_no}}\", \"AccountingDate\": \"{{posting_date}}\", \"Lines\": [{{#lines}}{\"LineNumber\": {{line_number}}, \"Account\": \"{{gl_account_code}}\", \"Debit\": {{debit_amount}}, \"Credit\": {{credit_amount}}, \"CostCenter\": \"{{cost_centre_code}}\"}{{/lines}}]}",
    "response_mapping": {
      "success_path": "status",
      "success_value": "SUCCESS",
      "batch_ref_path": "batch_id",
      "error_path": "error.message"
    }
  }
}
```

### 4. Dry-Run Verification Command
Before enabling in production, test sample payloads with the dry-run CLI:
```powershell
backend\.venv\Scripts\python manage.py test_integration --company-code MOM --system tracker --sample path/to/sample_payload.json
```
The command:
1. Validates the JSON schema of `<company_code>/tracker.json`.
2. Resolves secrets and test transforms.
3. Prints mapped records and rejection reasons **without performing database writes**.

### 5. Cases That DO Require Code
The configuration-driven engine handles all standard REST/JSON APIs. Custom code or an edge gateway adapter is needed only for:
1. **Raw Device Binary / TCP Protocols**: Devices communicating via raw binary sockets (e.g. Teltonika Codec 8/8E, Ruptela, Queclink) require a TCP listener service to parse binary frames into JSON before pushing to `/api/v1/integrations/tracker/telemetry`.
2. **Oracle EBS Interface Tables & FBDI Files**: Systems requiring Oracle E-Business Suite direct database staging table inserts or File-Based Data Import (FBDI) zipped CSV files require a staging ETL connector.
3. **SOAP / XML Services**: Web services requiring WSDL, SOAP envelopes, or XML payloads require a translation gateway or custom transport adapter.

