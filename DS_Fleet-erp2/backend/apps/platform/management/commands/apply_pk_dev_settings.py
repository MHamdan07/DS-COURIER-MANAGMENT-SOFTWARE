import datetime
import os
from pathlib import Path
import subprocess
import urllib.parse
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
import environ

from apps.platform.models import AuditLog, Company, Currency, Setting


def create_dev_backup(base_dir: Path) -> Path:
    """
    Creates a pre-change pg_dump backup of momentum_dev without exposing credentials.
    """
    env = environ.Env()
    env_file = base_dir / "backend" / ".env"
    if env_file.exists():
        environ.Env.read_env(env_file)

    db_url = env.str("DATABASE_URL", default="")
    if not db_url:
        raise CommandError("Missing required environment variable: DATABASE_URL")
    parsed = urllib.parse.urlparse(db_url)
    username = parsed.username or ""
    password = parsed.password or ""
    hostname = parsed.hostname or "localhost"
    port = str(parsed.port or 5432)
    dbname = parsed.path.lstrip("/") or ""

    backups_dir = base_dir / "backups"
    backups_dir.mkdir(exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = backups_dir / f"momentum_dev_before_apply_pk_dev_settings_{timestamp}.dump"

    pg_dump_path = r"C:\Program Files\PostgreSQL\17\bin\pg_dump.exe"
    if not Path(pg_dump_path).exists():
        pg_dump_path = r"C:\Program Files\PostgreSQL\18\bin\pg_dump.exe"

    if not Path(pg_dump_path).exists():
        raise CommandError(f"pg_dump executable not found at {pg_dump_path}")

    env_vars = os.environ.copy()
    env_vars["PGPASSWORD"] = password

    cmd = [
        pg_dump_path,
        "-h", hostname,
        "-p", port,
        "-U", username,
        "-F", "c",
        "-b",
        "-v",
        "-f", str(backup_file),
        dbname,
    ]

    res = subprocess.run(cmd, env=env_vars, capture_output=True, text=True)
    if res.returncode != 0:
        raise CommandError(f"pg_dump backup failed (exit {res.returncode}): {res.stderr}")

    return backup_file


class Command(BaseCommand):
    help = (
        "Updates Pakistan localization settings for momentum_dev only:\n"
        "- currency setting: AED -> PKR\n"
        "- timezone setting: Asia/Dubai -> Asia/Karachi\n"
        "- company HQ base_currency: AED -> PKR\n"
        "Default: dry-run. Pass --execute to apply changes after backup."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--execute",
            action="store_true",
            default=False,
            help="Actually apply changes to the database (triggers pg_dump backup and AuditLog records)",
        )

    def handle(self, *args, **options):
        execute = options.get("execute", False)
        base_dir = Path(__file__).resolve().parent.parent.parent.parent.parent

        self.stdout.write(self.style.MIGRATE_HEADING("=== Pakistan Dev Settings Migration ==="))
        self.stdout.write(f"Mode: {'EXECUTE' if execute else 'DRY-RUN (default)'}\n")

        # 1. Fetch Setting: currency_code
        curr_setting = Setting.objects.filter(company_id__isnull=True, setting_key="currency_code").first()
        curr_setting_old = curr_setting.setting_value if curr_setting else None
        curr_setting_new = "PKR"

        # 2. Fetch Setting: timezone
        tz_setting = Setting.objects.filter(company_id__isnull=True, setting_key="timezone").first()
        tz_setting_old = tz_setting.setting_value if tz_setting else None
        tz_setting_new = "Asia/Karachi"

        # 3. Fetch Company: HQ
        hq_company = Company.objects.filter(code="HQ").first()
        if not hq_company:
            hq_company = Company.objects.first()

        hq_curr_old = hq_company.base_currency.code if (hq_company and hq_company.base_currency) else None
        hq_curr_new = "PKR"

        self.stdout.write("Proposed changes:")
        self.stdout.write(f"  1. Global Setting 'currency_code': {repr(curr_setting_old)} -> {repr(curr_setting_new)}")
        self.stdout.write(f"  2. Global Setting 'timezone':      {repr(tz_setting_old)} -> {repr(tz_setting_new)}")
        if hq_company:
            self.stdout.write(f"  3. Company [{hq_company.code}] base_currency: {repr(hq_curr_old)} -> {repr(hq_curr_new)}")
        else:
            self.stdout.write("  3. Company [HQ]: Not found!")

        if not execute:
            self.stdout.write("\n" + self.style.WARNING("[DRY-RUN] No changes were made to the database."))
            self.stdout.write("Run with --execute to perform pre-change backup, update records, and log AuditLog entries.")
            return

        # EXECUTE MODE
        self.stdout.write("\n" + self.style.MIGRATE_HEADING("Executing changes..."))

        # Step 1: Pre-change backup
        self.stdout.write("Creating pg_dump backup...")
        backup_file = create_dev_backup(base_dir)
        size_bytes = backup_file.stat().st_size
        self.stdout.write(self.style.SUCCESS(f"Backup created: {backup_file.name} ({size_bytes:,} bytes)"))

        with transaction.atomic():
            # Ensure PKR Currency exists
            pkr_currency, _ = Currency.objects.get_or_create(
                code="PKR",
                defaults={"name": "Pakistani Rupee", "decimal_places": 2},
            )

            # 1. Update currency_code setting
            if curr_setting:
                old_val = {"setting_value": curr_setting.setting_value}
                curr_setting.setting_value = curr_setting_new
                curr_setting.save(update_fields=["setting_value", "updated_at"])
                AuditLog.objects.create(
                    action="update",
                    entity_type="Setting",
                    entity_id=curr_setting.id,
                    old_values=old_val,
                    new_values={"setting_value": curr_setting_new},
                )
                self.stdout.write(self.style.SUCCESS("  Updated global setting 'currency_code' -> 'PKR'"))
            else:
                new_s = Setting.objects.create(setting_key="currency_code", setting_value="PKR")
                AuditLog.objects.create(
                    action="create",
                    entity_type="Setting",
                    entity_id=new_s.id,
                    old_values=None,
                    new_values={"setting_value": "PKR"},
                )
                self.stdout.write(self.style.SUCCESS("  Created global setting 'currency_code' -> 'PKR'"))

            # 2. Update timezone setting
            if tz_setting:
                old_val = {"setting_value": tz_setting.setting_value}
                tz_setting.setting_value = tz_setting_new
                tz_setting.save(update_fields=["setting_value", "updated_at"])
                AuditLog.objects.create(
                    action="update",
                    entity_type="Setting",
                    entity_id=tz_setting.id,
                    old_values=old_val,
                    new_values={"setting_value": tz_setting_new},
                )
                self.stdout.write(self.style.SUCCESS("  Updated global setting 'timezone' -> 'Asia/Karachi'"))
            else:
                new_s = Setting.objects.create(setting_key="timezone", setting_value="Asia/Karachi")
                AuditLog.objects.create(
                    action="create",
                    entity_type="Setting",
                    entity_id=new_s.id,
                    old_values=None,
                    new_values={"setting_value": "Asia/Karachi"},
                )
                self.stdout.write(self.style.SUCCESS("  Created global setting 'timezone' -> 'Asia/Karachi'"))

            # 3. Update Company HQ base currency
            if hq_company:
                old_curr_code = hq_company.base_currency.code if hq_company.base_currency else None
                hq_company.base_currency = pkr_currency
                hq_company.save(update_fields=["base_currency", "updated_at"])
                AuditLog.objects.create(
                    company=hq_company,
                    action="update",
                    entity_type="Company",
                    entity_id=hq_company.id,
                    old_values={"base_currency": old_curr_code},
                    new_values={"base_currency": "PKR"},
                )
                self.stdout.write(self.style.SUCCESS(f"  Updated Company [{hq_company.code}] base_currency -> 'PKR'"))

        self.stdout.write("\n" + self.style.SUCCESS("Successfully applied Pakistan dev settings!"))
