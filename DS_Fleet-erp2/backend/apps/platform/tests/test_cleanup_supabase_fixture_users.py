import csv
from pathlib import Path
from unittest.mock import MagicMock
import pytest
from django.conf import settings
from django.core.management import call_command
from apps.platform.models import User


class MockResponse:
    def __init__(self, status_code, json_data):
        self.status_code = status_code
        self._json_data = json_data
        self.text = str(json_data)

    def json(self):
        return self._json_data


@pytest.mark.django_db
def test_cleanup_supabase_fixture_users_dry_run_writes_no_file(monkeypatch, tmp_path):
    """Verify that --dry-run writes NO files to docs/."""
    # Point docs dir to tmp_path
    monkeypatch.setattr(settings, "BASE_DIR", tmp_path / "backend")
    (tmp_path / "backend").mkdir(parents=True, exist_ok=True)
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)

    # Mock requests to Supabase
    mock_users = [
        {"id": "00000000-0000-0000-0000-000000000001", "email": "realuser@tuf.edu.pk", "created_at": "2026-10-01T00:00:00Z"},
        {"id": "11111111-1111-1111-1111-111111111111", "email": "newhire_test1@momentum.ae", "created_at": "2026-10-15T00:00:00Z"},
    ]

    def mock_get(url, *args, **kwargs):
        return MockResponse(200, {"users": mock_users})

    monkeypatch.setattr("requests.get", mock_get)

    call_command("cleanup_supabase_fixture_users", "--dry-run")

    # Assert no CSV file was created in docs
    csv_files = list(docs_dir.glob("*.csv"))
    assert len(csv_files) == 0, f"Expected 0 CSV files in dry-run, but found: {csv_files}"


@pytest.mark.django_db
def test_cleanup_supabase_fixture_users_execute_never_overwrites_csv(monkeypatch, tmp_path):
    """Verify that --execute creates non-colliding CSV files and never overwrites an existing file."""
    # Point docs dir to tmp_path
    monkeypatch.setattr(settings, "BASE_DIR", tmp_path / "backend")
    (tmp_path / "backend").mkdir(parents=True, exist_ok=True)
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)

    # Pre-populate base CSV with existing content
    base_csv = docs_dir / "supabase_deleted_users_2026-10-15.csv"
    original_content = "uid,email,created_at\noriginal_id,original@momentum.ae,2026-10-15T00:00:00Z\n"
    base_csv.write_text(original_content, encoding="utf-8")

    mock_users = [
        {"id": "22222222-2222-2222-2222-222222222222", "email": "newhire_batch2@momentum.ae", "created_at": "2026-10-15T12:00:00Z"},
    ]

    def mock_get(url, *args, **kwargs):
        return MockResponse(200, {"users": mock_users})

    def mock_delete(url, *args, **kwargs):
        return MockResponse(200, {})

    monkeypatch.setattr("requests.get", mock_get)
    monkeypatch.setattr("requests.delete", mock_delete)

    # 1. Execute run 1 -> must create _run2.csv and NOT overwrite base_csv
    call_command("cleanup_supabase_fixture_users", "--execute")

    assert base_csv.read_text(encoding="utf-8") == original_content, "Base CSV was overwritten!"
    run2_csv = docs_dir / "supabase_deleted_users_2026-10-15_run2.csv"
    assert run2_csv.exists(), "Expected supabase_deleted_users_2026-10-15_run2.csv to be created."
    run2_content = run2_csv.read_text(encoding="utf-8")
    assert "newhire_batch2@momentum.ae" in run2_content

    # 2. Execute run 2 -> must create _run3.csv and NOT overwrite run2_csv or base_csv
    call_command("cleanup_supabase_fixture_users", "--execute")

    assert base_csv.read_text(encoding="utf-8") == original_content, "Base CSV was overwritten on second run!"
    assert run2_csv.read_text(encoding="utf-8") == run2_content, "Run 2 CSV was overwritten on second run!"
    run3_csv = docs_dir / "supabase_deleted_users_2026-10-15_run3.csv"
    assert run3_csv.exists(), "Expected supabase_deleted_users_2026-10-15_run3.csv to be created."
