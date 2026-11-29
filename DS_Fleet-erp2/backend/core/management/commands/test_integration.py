import json
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError

from core.integrations.config import IntegrationConfigError, load_integration_config
from core.integrations.mapper import map_records
from core.integrations.templates import render_outbound_template


class Command(BaseCommand):
    help = (
        "Dry-run command: validates integration configuration and prints mapped records "
        "from a sample JSON payload without saving anything to the database."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--company-code",
            required=True,
            help="Company code owning the integration config (e.g. MOM)",
        )
        parser.add_argument(
            "--system",
            required=True,
            choices=["tracker", "fuel", "oracle"],
            help="Integration target system",
        )
        parser.add_argument(
            "--sample",
            required=True,
            help="Path to sample JSON file to test mapping against",
        )

    def handle(self, *args, **options):
        company_code = options["company_code"]
        system = options["system"]
        sample_path = Path(options["sample"]).resolve()

        self.stdout.write(self.style.NOTICE(f"=== Testing Integration: {system} for {company_code} ==="))

        # 1. Load and validate configuration
        try:
            config = load_integration_config(company_code, system)
        except IntegrationConfigError as exc:
            raise CommandError(f"Configuration validation failed: {exc}")

        if not config:
            raise CommandError(
                f"Integration '{system}' is disabled or configuration file not found for company '{company_code}'."
            )

        self.stdout.write(self.style.SUCCESS(f"Config loaded successfully from: {config.file_path}"))
        self.stdout.write(f"Mode: {config.mode} | Enabled: {config.enabled}")

        # 2. Read and parse sample file
        if not sample_path.exists():
            raise CommandError(f"Sample file not found at: {sample_path}")

        try:
            with open(sample_path, "r", encoding="utf-8") as f:
                sample_data = json.load(f)
        except json.JSONDecodeError as exc:
            raise CommandError(f"Sample file contains invalid JSON: {exc}")
        except Exception as exc:
            raise CommandError(f"Could not read sample file: {exc}")

        # 3. Test Mapping / Templates
        if system == "oracle" and config.template and isinstance(sample_data, dict) and "lines" in sample_data:
            self.stdout.write("\nTesting Oracle outbound template rendering...")
            try:
                rendered = render_outbound_template(
                    config.template.template,
                    header=sample_data,
                    lines=sample_data.get("lines"),
                )
                self.stdout.write(self.style.SUCCESS("Template rendered successfully:"))
                self.stdout.write(json.dumps(rendered, indent=2, default=str))
            except Exception as exc:
                raise CommandError(f"Template rendering failed: {exc}")

        if config.mapping:
            self.stdout.write("\nExecuting declarative field mapping...")
            accepted, rejected = map_records(sample_data, config.mapping)

            self.stdout.write(f"Accepted records: {len(accepted)}")
            self.stdout.write(f"Rejected records: {len(rejected)}")

            if rejected:
                self.stdout.write(self.style.WARNING("\nRejection Details:"))
                for i, r in enumerate(rejected[:10], start=1):
                    self.stdout.write(f"  {i}. Reason: {r['reason']}")
                if len(rejected) > 10:
                    self.stdout.write(f"  ... and {len(rejected) - 10} more.")

            if accepted:
                self.stdout.write(self.style.SUCCESS("\nSample Mapped Output (first 3 records):"))
                self.stdout.write(json.dumps(accepted[:3], indent=2, default=str))

        self.stdout.write(self.style.SUCCESS("\nDry-run completed successfully without database modifications."))
