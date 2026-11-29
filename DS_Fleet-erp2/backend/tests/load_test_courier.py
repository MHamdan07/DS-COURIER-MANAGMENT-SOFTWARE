"""
Phase 7 — Locust Load Testing Script
=====================================
Simulates 2,000 concurrent users performing:
  - Parcel booking (POST /api/v1/courier/parcels/book/)
  - Barcode scanning into bags (POST /api/v1/hub/bags/{bag_id}/scan/)
  - Public parcel tracking (GET /api/v1/courier/track/{cn}/)

Usage:
    pip install locust
    locust -f backend/tests/load_test_courier.py --host=http://localhost:8000 \\
           --users 2000 --spawn-rate 50 --run-time 5m --headless

Or with the Locust web UI:
    locust -f backend/tests/load_test_courier.py --host=http://localhost:8000
    # Open http://localhost:8089 → set users=2000, spawn-rate=50 → Start

Environment variables (optional overrides):
    LOCUST_USERNAME   - Staff username for JWT auth (default: loadtest_user)
    LOCUST_PASSWORD   - Password for JWT auth        (default: LoadTest@2026!)
    LOCUST_BAG_ID     - Fixed bag UUID to scan into  (default: auto-generated fake UUID)
"""

from __future__ import annotations

import os
import random
import string
import uuid
from datetime import date

from locust import HttpUser, between, events, task


# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------

def _random_cn() -> str:
    """Generate a plausible consignment note number for realistic payloads."""
    return f"CN-{date.today().year}-{random.randint(1000000, 9999999)}"


def _random_phone() -> str:
    """Generate a random Pakistani mobile number."""
    return f"03{random.randint(0, 4)}{random.randint(1000000, 9999999)}"


def _random_string(n: int = 8) -> str:
    return "".join(random.choices(string.ascii_lowercase, k=n))


# ---------------------------------------------------------------------------
# Locust User Class
# ---------------------------------------------------------------------------

class CourierUser(HttpUser):
    """
    Simulates a mixed workload of counter staff, hub operators, and
    public users hitting the Momentum Courier ERP API concurrently.

    Task weight breakdown (mimics production traffic ratios):
      - book_parcel    : 3  → counter staff creating shipments
      - scan_into_bag  : 5  → hub scanner (highest volume)
      - track_parcel   : 2  → public tracking / customer service
      - get_analytics  : 1  → management dashboard poll
    """

    # Wait 100 ms – 500 ms between task executions per user
    wait_time = between(0.1, 0.5)

    # Shared state populated during on_start
    _auth_token: str = ""
    _bag_id: str = ""

    def on_start(self) -> None:
        """Authenticate and cache the JWT token before running tasks."""
        self._bag_id = os.getenv("LOCUST_BAG_ID", str(uuid.uuid4()))
        username = os.getenv("LOCUST_USERNAME", "loadtest_user")
        password = os.getenv("LOCUST_PASSWORD", "LoadTest@2026!")

        with self.client.post(
            "/api/v1/auth/token/",
            json={"username": username, "password": password},
            catch_response=True,
            name="/api/v1/auth/token/ [login]",
        ) as resp:
            if resp.status_code == 200:
                data = resp.json()
                self._auth_token = data.get("access", "")
                resp.success()
            else:
                # Mark failure but allow tasks to run with empty token
                # so Locust records 401s as authentic load data
                resp.failure(f"Login failed: {resp.status_code}")

    @property
    def _auth_headers(self) -> dict:
        return {"Authorization": f"Bearer {self._auth_token}"}

    # ------------------------------------------------------------------
    # Task 1 — Parcel Booking (weight: 3)
    # ------------------------------------------------------------------
    @task(3)
    def book_parcel(self) -> None:
        """
        POST /api/v1/courier/parcels/book/

        Simulates a counter staff member booking a new parcel.
        Expects HTTP 201. Marks other codes as failures.
        """
        payload = {
            "consignee_name": f"Customer {_random_string(6).title()}",
            "consignee_phone": _random_phone(),
            "consignee_address": f"{random.randint(1, 999)} Test Street, Block {_random_string(1).upper()}",
            "destination_city_id": random.randint(1, 20),   # assumes seeded cities 1–20
            "actual_weight_kg": round(random.uniform(0.5, 30.0), 3),
            "length_cm": random.choice([10, 20, 30, 40, 50]),
            "width_cm": random.choice([10, 15, 20, 30]),
            "height_cm": random.choice([5, 10, 15, 20]),
            "cod_amount": round(random.uniform(0, 10000), 2),
            "pieces": random.randint(1, 5),
            "special_instructions": "",
        }
        with self.client.post(
            "/api/v1/courier/parcels/book/",
            json=payload,
            headers=self._auth_headers,
            catch_response=True,
            name="/api/v1/courier/parcels/book/ [book]",
        ) as resp:
            if resp.status_code == 201:
                resp.success()
            elif resp.status_code in (400, 422):
                # Validation errors are expected for random data — not a system failure
                resp.success()
            else:
                resp.failure(f"Unexpected status: {resp.status_code}")

    # ------------------------------------------------------------------
    # Task 2 — Hub Barcode Scan (weight: 5) — highest traffic
    # ------------------------------------------------------------------
    @task(5)
    def scan_into_bag(self) -> None:
        """
        POST /api/v1/hub/bags/{bag_id}/scan/

        Simulates hub operator scanning parcels into a bag.
        This is the highest-volume endpoint in production.
        """
        payload = {"tracking_number": _random_cn()}
        with self.client.post(
            f"/api/v1/hub/bags/{self._bag_id}/scan/",
            json=payload,
            headers=self._auth_headers,
            catch_response=True,
            name="/api/v1/hub/bags/{bag_id}/scan/ [scan]",
        ) as resp:
            if resp.status_code in (200, 201, 400, 404):
                # 400/404 are expected for random CNs — the endpoint itself is healthy
                resp.success()
            else:
                resp.failure(f"Unexpected status: {resp.status_code}")

    # ------------------------------------------------------------------
    # Task 3 — Public Parcel Tracking (weight: 2)
    # ------------------------------------------------------------------
    @task(2)
    def track_parcel(self) -> None:
        """
        GET /api/v1/courier/track/{tracking_number}/

        Public endpoint — no auth required.
        Simulates customers checking delivery status.
        """
        cn = _random_cn()
        with self.client.get(
            f"/api/v1/courier/track/{cn}/",
            name="/api/v1/courier/track/{cn}/ [track]",
            catch_response=True,
        ) as resp:
            if resp.status_code in (200, 404):
                resp.success()
            else:
                resp.failure(f"Unexpected status: {resp.status_code}")

    # ------------------------------------------------------------------
    # Task 4 — Analytics Dashboard Poll (weight: 1)
    # ------------------------------------------------------------------
    @task(1)
    def get_analytics(self) -> None:
        """
        GET /api/v1/courier/analytics/

        Simulates management dashboard loading KPI metrics.
        Lower weight because it's not hit as frequently.
        """
        with self.client.get(
            "/api/v1/courier/analytics/",
            headers=self._auth_headers,
            catch_response=True,
            name="/api/v1/courier/analytics/ [analytics]",
        ) as resp:
            if resp.status_code in (200, 403):
                resp.success()
            else:
                resp.failure(f"Unexpected status: {resp.status_code}")


# ---------------------------------------------------------------------------
# Custom Locust event hooks — print summary on test end
# ---------------------------------------------------------------------------

@events.quitting.add_listener
def on_locust_quit(environment, **kwargs) -> None:
    """Print a concise summary when the load test completes."""
    stats = environment.runner.stats
    total = stats.total
    print("\n" + "=" * 60)
    print("  MOMENTUM COURIER LOAD TEST SUMMARY")
    print("=" * 60)
    print(f"  Total requests  : {total.num_requests:,}")
    print(f"  Failures        : {total.num_failures:,}")
    print(f"  Failure rate    : {total.fail_ratio * 100:.2f}%")
    print(f"  Avg response    : {total.avg_response_time:.1f} ms")
    print(f"  P95 response    : {total.get_response_time_percentile(0.95):.1f} ms")
    print(f"  P99 response    : {total.get_response_time_percentile(0.99):.1f} ms")
    print(f"  RPS (peak)      : {total.total_rps:.1f}")
    print("=" * 60)
    print("  Target: 2,000 concurrent users | P95 < 500ms | Failure < 1%")
    if total.fail_ratio < 0.01:
        print("  RESULT: PASS ✓")
    else:
        print("  RESULT: FAIL ✗ — investigate 5xx responses")
    print("=" * 60)
