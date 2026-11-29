# Data migration to clean up duplicate empty draft rate cards and fix contract types if needed
# DO NOT RUN AUTOMATICALLY - Provided for manual execution if requested.

from django.db import migrations


def cleanup_duplicate_draft_rate_cards(apps, schema_editor):
    RateCard = apps.get_model('masterdata', 'RateCard')
    Contract = apps.get_model('masterdata', 'Contract')

    # 1. Clean up known empty duplicate draft rate card for CTR-XYZ-001
    # ID: 8c3852a1-cd6c-4df7-9d4e-50fc7b581791
    empty_duplicate_id = '8c3852a1-cd6c-4df7-9d4e-50fc7b581791'
    RateCard.objects.filter(id=empty_duplicate_id, status='draft', lines__isnull=True).delete()

    # 2. General cleanup: Find duplicate draft rate cards for the same contract and valid_from that have 0 lines
    contracts = Contract.objects.all()
    for contract in contracts:
        cards = RateCard.objects.filter(contract=contract, status='draft').order_by('valid_from', 'created_at')
        seen_dates = set()
        for card in cards:
            if card.valid_from in seen_dates:
                # If duplicate draft with no lines, delete it
                if not card.lines.exists():
                    card.delete()
            else:
                seen_dates.add(card.valid_from)

    # 3. Update CTR-XYZ-001 contract_type to 'per_trip' if it was intended as Per Trip Agreement
    Contract.objects.filter(contract_no='CTR-XYZ-001', contract_type='service_agreement').update(
        contract_type='per_trip'
    )


def reverse_cleanup(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('masterdata', '0004_remove_incident_trip_id_incident_trip'),
    ]

    operations = [
        migrations.RunPython(cleanup_duplicate_draft_rate_cards, reverse_cleanup),
    ]
