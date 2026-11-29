import datetime
from decimal import Decimal
import uuid
from django.db import models, transaction
from django.utils import timezone
from core.exceptions import BusinessRuleViolation
from apps.masterdata.models import Contract, RateCard, RateCardLine


def activate_rate_card(rate_card_id: uuid.UUID, user=None) -> RateCard:
    """
    Activates a rate card for a contract.
    Does NOT mark earlier cards 'superseded'.
    If an earlier active card has no valid_to or ends on/after the new valid_from,
    adjusts its valid_to = new valid_from - 1 day, keeping it 'active' so historical
    dates still match their effective rates.
    """
    with transaction.atomic():
        card = (
            RateCard.objects.select_for_update()
            .select_related("contract")
            .filter(id=rate_card_id)
            .first()
        )
        if not card:
            raise BusinessRuleViolation(f"Rate card {rate_card_id} not found.")

        if card.contract.status == "terminated":
            raise BusinessRuleViolation("Cannot activate rate card for a terminated contract.")

        # Find existing active rate cards of the same contract
        overlapping_cards = (
            RateCard.objects.select_for_update()
            .filter(
                contract_id=card.contract_id,
                status="active",
            )
            .exclude(id=card.id)
        )

        for existing in overlapping_cards:
            if existing.valid_from >= card.valid_from:
                raise BusinessRuleViolation(
                    f"Cannot activate rate card: Another active card ({existing.id}) "
                    f"already begins on or after {card.valid_from}."
                )

            new_end = card.valid_from - datetime.timedelta(days=1)
            if existing.valid_to is None or existing.valid_to >= card.valid_from:
                if new_end < existing.valid_from:
                    raise BusinessRuleViolation(
                        f"Cannot adjust preceding card ({existing.id}): "
                        f"new valid_from {card.valid_from} precedes existing start {existing.valid_from}."
                    )
                existing.valid_to = new_end
            existing.status = "expired"
            existing.save(update_fields=["valid_to", "status", "updated_at"])

        card.status = "active"
        card.save(update_fields=["status", "updated_at"])
        return card


def get_applicable_rate(
    contract_id: uuid.UUID,
    charge_type: str,
    vehicle_type_id: uuid.UUID,
    route_id: uuid.UUID | None = None,
    date: datetime.date | None = None,
) -> Decimal | None:
    """
    Looks up the active rate line valid on the target date for a contract,
    charge_type, vehicle_type, and optional route.
    """
    if date is None:
        date = timezone.now().date()

    rate_card = (
        RateCard.objects.filter(
            contract_id=contract_id,
            status__in=["active", "expired", "superseded"],
            valid_from__lte=date,
        )
        .filter(models.Q(valid_to__isnull=True) | models.Q(valid_to__gte=date))
        .order_by("-valid_from")
        .first()
    )
    if not rate_card:
        return None

    line_qs = RateCardLine.objects.filter(
        rate_card=rate_card,
        charge_type=charge_type,
        vehicle_type_id=vehicle_type_id,
    )

    if route_id:
        line = line_qs.filter(route_id=route_id).first()
        if not line:
            # Fall back to route-agnostic line if available
            line = line_qs.filter(route_id__isnull=True).first()
    else:
        line = line_qs.filter(route_id__isnull=True).first()

    return line.rate if line else None


def create_rate_card_version(
    contract_id: uuid.UUID,
    valid_from: datetime.date,
    valid_to: datetime.date | None = None,
    user=None,
) -> RateCard:
    """
    Creates a new rate card version for a contract.
    Ensures no version with the same valid_from exists for the contract.
    Copies rate lines from the previous version of the SAME contract, or starts empty.
    Never copies from another contract.
    """
    with transaction.atomic():
        contract = Contract.objects.filter(id=contract_id).first()
        if not contract:
            raise BusinessRuleViolation(f"Contract {contract_id} not found.")

        if valid_to and valid_to < valid_from:
            raise BusinessRuleViolation("Valid to date cannot precede valid from date.")

        if RateCard.objects.filter(contract_id=contract_id, valid_from=valid_from).exists():
            raise BusinessRuleViolation(
                f"A rate card version starting on {valid_from} already exists for contract {contract.contract_no}."
            )

        card = RateCard.objects.create(
            contract=contract,
            valid_from=valid_from,
            valid_to=valid_to,
            status="draft",
        )

        previous_card = (
            RateCard.objects.filter(contract_id=contract_id, valid_from__lt=valid_from)
            .exclude(id=card.id)
            .order_by("-valid_from", "-created_at")
            .first()
        )
        if not previous_card:
            previous_card = (
                RateCard.objects.filter(contract_id=contract_id, status="active")
                .exclude(id=card.id)
                .order_by("-valid_from", "-created_at")
                .first()
            )

        if previous_card:
            lines_to_create = [
                RateCardLine(
                    rate_card=card,
                    charge_type=line.charge_type,
                    route=line.route,
                    vehicle_type=line.vehicle_type,
                    unit=line.unit,
                    rate=line.rate,
                )
                for line in previous_card.lines.all()
            ]
            if lines_to_create:
                RateCardLine.objects.bulk_create(lines_to_create)

        return card
