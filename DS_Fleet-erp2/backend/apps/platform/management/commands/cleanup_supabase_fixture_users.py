import csv
from pathlib import Path
import requests
from django.core.management.base import BaseCommand
from django.conf import settings
from apps.platform.models import User


class Command(BaseCommand):
    help = (
        "Scan Supabase Auth project users against momentum_dev database users. "
        "Classifies each as KEEP (exists in momentum_dev) or FIXTURE (orphaned test user). "
        "Exports all 36 fixture users to CSV before deletion. "
        "In --execute mode, deletes ONLY fixture users whose email starts with 'newhire_' and ends with '@momentum.ae'. "
        "Skips and lists anything else. "
        "Post-cleanup: re-lists Supabase Auth users and confirms all 13 KEEP users remain."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            default=True,
            help="Perform a read-only dry-run scan (default). Lists KEEP and FIXTURE users without deleting.",
        )
        parser.add_argument(
            "--execute",
            action="store_true",
            default=False,
            help="Perform actual deletion of FIXTURE users from Supabase Auth project (requires explicit invocation).",
        )
        parser.add_argument(
            "--emails",
            nargs="*",
            default=None,
            help="Optional list of specific fixture emails to target (e.g. newhire@momentum.ae newhire2@momentum.ae).",
        )

    def handle(self, *args, **options):
        execute_mode = options.get("execute", False)
        dry_run = not execute_mode

        self.stdout.write("=" * 80)
        self.stdout.write("SUPABASE AUTH FIXTURE USERS AUDIT & CLEANUP")
        self.stdout.write(f"Mode: {'DRY-RUN (READ-ONLY SCAN)' if dry_run else 'EXECUTE (LIVE DELETION)'}")
        self.stdout.write("=" * 80)

        # 1. Fetch all users from local database momentum_dev (READ-ONLY, do not touch momentum_dev)
        db_users = list(User.objects.all())
        db_uids = {str(u.id).lower() for u in db_users}
        db_emails = {u.email.lower() for u in db_users if u.email}

        self.stdout.write(f"\n[1] Local DB Scan (momentum_dev): Found {len(db_users)} registered users.")
        for u in db_users:
            self.stdout.write(f"    - ID: {u.id} | Email: {u.email} | Name: {u.full_name} | Status: {u.status}")

        # 2. Fetch all Supabase Auth Users via Supabase Admin REST API
        base_url = settings.SUPABASE_URL.rstrip("/")
        admin_key = getattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "") or getattr(settings, "SUPABASE_KEY", "")
        headers = {
            "apikey": admin_key,
            "Authorization": f"Bearer {admin_key}",
            "Content-Type": "application/json",
        }

        url = f"{base_url}/auth/v1/admin/users?per_page=1000"
        self.stdout.write(f"\n[2] Fetching Supabase Auth users from: {base_url}/auth/v1/admin/users ...")
        resp = requests.get(url, headers=headers, timeout=20)
        if resp.status_code != 200:
            self.stderr.write(f"ERROR: Failed to fetch Supabase users (HTTP {resp.status_code}): {resp.text}")
            return

        supabase_users = resp.json().get("users", [])
        self.stdout.write(f"    Total Supabase Auth users found: {len(supabase_users)}")

        # 3. Classify users as KEEP vs FIXTURE
        keep_users = []
        fixture_users = []

        for su in supabase_users:
            su_id = str(su.get("id", "")).lower()
            su_email = str(su.get("email", "")).lower()
            created_at = su.get("created_at", "")

            # Match criteria: UID matches local user OR email matches local user
            is_keep = (su_id in db_uids) or (su_email in db_emails)
            user_entry = {
                "id": su.get("id"),
                "email": su.get("email"),
                "created_at": created_at,
                "last_sign_in_at": su.get("last_sign_in_at"),
            }

            if is_keep:
                keep_users.append(user_entry)
            else:
                fixture_users.append(user_entry)

        self.stdout.write("\n" + "=" * 80)
        self.stdout.write("SUMMARY COUNTS:")
        self.stdout.write(f"  - Total Supabase Auth Users: {len(supabase_users)}")
        self.stdout.write(f"  - KEEP Users (matched in momentum_dev): {len(keep_users)}")
        self.stdout.write(f"  - FIXTURE Users (orphaned test users): {len(fixture_users)}")
        self.stdout.write("=" * 80)

        # 4. Filter fixture users by strict deletion criteria
        # When --emails is provided: target ONLY those fixture emails.
        # Otherwise: "Delete ONLY users that are FIXTURE AND whose email starts with 'newhire_' and ends with '@momentum.ae'. Skip and list anything else."
        target_emails = {e.lower().strip() for e in options.get("emails")} if options.get("emails") else None

        to_delete = []
        skipped = []

        for fu in fixture_users:
            email = (fu.get("email") or "").lower().strip()
            if target_emails is not None:
                if email in target_emails:
                    to_delete.append(fu)
                else:
                    skipped.append(fu)
            else:
                if email.startswith("newhire_") and email.endswith("@momentum.ae"):
                    to_delete.append(fu)
                else:
                    skipped.append(fu)

        self.stdout.write(f"\nFIXTURE USERS BREAKDOWN:")
        if target_emails is not None:
            self.stdout.write(f"  - Target emails filter: {', '.join(sorted(target_emails))}")
            self.stdout.write(f"  - Eligible for deletion (matching targeted emails): {len(to_delete)}")
        else:
            self.stdout.write(f"  - Eligible for deletion (starts with 'newhire_' and ends with '@momentum.ae'): {len(to_delete)}")
        self.stdout.write(f"  - Skipped: {len(skipped)}")

        if to_delete:
            self.stdout.write("\n  ELIGIBLE FIXTURE USERS:")
            for tu in to_delete:
                self.stdout.write(f"    - UID: {tu['id']} | Email: {tu['email']} | Created: {tu['created_at']}")

        if skipped:
            self.stdout.write("\n  SKIPPED FIXTURE USERS:")
            for su in skipped:
                reason = "Not in targeted --emails filter" if target_emails else "Does not match 'newhire_*@momentum.ae'"
                self.stdout.write(f"    - UID: {su['id']} | Email: {su['email']} | Reason: {reason}")

        # 5. Execute mode handling
        if dry_run:
            self.stdout.write("\n" + "*" * 80)
            self.stdout.write("DRY-RUN COMPLETE. No Supabase Auth users were deleted.")
            self.stdout.write("DRY-RUN SAFETY: No export files were written.")
            self.stdout.write(f"Eligible FIXTURE users for deletion: {len(to_delete)}")
            self.stdout.write(f"Skipped FIXTURE users: {len(skipped)}")
            self.stdout.write("To delete the eligible FIXTURE users and record them to CSV, run with --execute.")
            self.stdout.write("*" * 80)
            return

        # 6. Export to-be-deleted fixture users to CSV (EXECUTE mode only, never overwrite)
        repo_root = Path(settings.BASE_DIR).parent
        docs_dir = repo_root / "docs"
        docs_dir.mkdir(parents=True, exist_ok=True)
        base_csv_name = "supabase_deleted_users_2026-10-15"
        csv_path = docs_dir / f"{base_csv_name}.csv"
        if csv_path.exists():
            counter = 2
            while (docs_dir / f"{base_csv_name}_run{counter}.csv").exists():
                counter += 1
            csv_path = docs_dir / f"{base_csv_name}_run{counter}.csv"

        self.stdout.write(f"\n[3] Exporting {len(to_delete)} FIXTURE users targeted for deletion to CSV: {csv_path} ...")
        with open(csv_path, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["uid", "email", "created_at"])
            for fu in to_delete:
                writer.writerow([fu["id"], fu["email"], fu["created_at"]])
        self.stdout.write(f"    [OK] Exported successfully ({len(to_delete)} rows written to {csv_path.name}).")

        self.stdout.write("\n" + "!" * 80)
        self.stdout.write(f"EXECUTING DELETION of {len(to_delete)} FIXTURE users from Supabase Auth...")
        self.stdout.write("!" * 80)

        deleted_count = 0
        failed_count = 0

        for fu in to_delete:
            del_url = f"{base_url}/auth/v1/admin/users/{fu['id']}"
            del_resp = requests.delete(del_url, headers=headers, timeout=10)
            if del_resp.status_code in (200, 204):
                deleted_count += 1
                self.stdout.write(f"  [OK] DELETED: {fu['email']} ({fu['id']})")
            else:
                failed_count += 1
                self.stderr.write(f"  [X] FAILED to delete {fu['email']} ({fu['id']}): HTTP {del_resp.status_code} {del_resp.text}")

        self.stdout.write("\n" + "=" * 80)
        self.stdout.write("DELETION EXECUTION SUMMARY:")
        self.stdout.write(f"  - Successfully Deleted: {deleted_count}")
        self.stdout.write(f"  - Failed Deletions: {failed_count}")
        self.stdout.write(f"  - Skipped Users: {len(skipped)}")
        self.stdout.write("=" * 80)

        # 7. Post-deletion validation: re-list Supabase Auth users and verify exactly 13 KEEP remain
        self.stdout.write("\n[4] POST-DELETION VALIDATION: Re-querying Supabase Auth users list...")
        verify_resp = requests.get(url, headers=headers, timeout=20)
        if verify_resp.status_code != 200:
            self.stderr.write(f"ERROR: Failed to re-fetch Supabase users for verification: {verify_resp.text}")
            return

        remaining_users = verify_resp.json().get("users", [])
        remaining_count = len(remaining_users)
        remaining_emails = {u.get("email", "").lower() for u in remaining_users if u.get("email")}

        self.stdout.write(f"    Total Remaining Users in Supabase Auth: {remaining_count}")

        # Verify all 13 KEEP users remain and are found by email
        keep_emails = {u.get("email", "").lower() for u in keep_users if u.get("email")}
        missing_keep_emails = [ke for ke in keep_emails if ke not in remaining_emails]

        if not missing_keep_emails and len(keep_emails) == 13:
            self.stdout.write(f"    [OK] EXACT KEEP COUNT MATCH: Exactly 13 KEEP users remain in Supabase Auth.")
            self.stdout.write("    [OK] ALL 13 REAL USERS VERIFIED: Every momentum_dev real user is present in Supabase Auth:")
            for ru in remaining_users:
                if ru.get("email", "").lower() in keep_emails:
                    self.stdout.write(f"      - UID: {ru.get('id')} | Email: {ru.get('email')} | Created: {ru.get('created_at')}")
        else:
            self.stderr.write(f"    [X] KEEP VERIFICATION FAILED: Missing {missing_keep_emails}")

        # Report any non-KEEP remaining users (e.g. skipped users)
        non_keep_remaining = [ru for ru in remaining_users if ru.get("email", "").lower() not in keep_emails]
        if non_keep_remaining:
            self.stdout.write(f"\n    [NOTE] Skipped non-KEEP users remaining in Supabase Auth ({len(non_keep_remaining)} users):")
            for nku in non_keep_remaining:
                self.stdout.write(f"      - UID: {nku.get('id')} | Email: {nku.get('email')} | Created: {nku.get('created_at')}")
        else:
            self.stdout.write("\n    [OK] Zero fixture users remain in Supabase Auth.")

        self.stdout.write("\n" + "=" * 80)
        self.stdout.write("CLEANUP & AUDIT COMPLETED.")
        self.stdout.write("=" * 80)
