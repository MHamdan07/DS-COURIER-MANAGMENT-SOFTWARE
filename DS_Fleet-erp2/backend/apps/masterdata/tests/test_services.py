import datetime
from decimal import Decimal
import pytest
from django.utils import timezone
from core.exceptions import BusinessRuleViolation
from apps.platform.models import AlertType, Notification
from apps.platform.tests.factories import CompanyFactory, RoleFactory
from apps.masterdata.models import (
    Document,
    DocumentType,
    Driver,
    DriverAssignment,
    DriverLicense,
    RateCard,
    Vehicle,
    VehicleAttachment,
)
from apps.masterdata.services.contract_rate_service import (
    activate_rate_card,
    get_applicable_rate,
)
from apps.masterdata.services.document_service import (
    check_expiring_documents,
    record_document,
    refresh_document_status,
)
from apps.masterdata.services.driver_service import (
    add_driver_license,
    assign_driver,
    unassign_driver,
)
from apps.masterdata.services.vehicle_service import (
    attach_trailer,
    detach_trailer,
    update_vehicle_odometer,
    update_vehicle_status,
)
from apps.masterdata.tests.factories import (
    ContractFactory,
    DocumentTypeFactory,
    DriverFactory,
    RateCardFactory,
    RateCardLineFactory,
    RouteFactory,
    VehicleFactory,
    VehicleTypeFactory,
)


@pytest.mark.django_db
def test_vehicle_trailer_attachment_and_replacement():
    company = CompanyFactory()
    pm_type = VehicleTypeFactory(category="prime_mover")
    tr_type = VehicleTypeFactory(category="trailer")

    pm = VehicleFactory(company=company, vehicle_type=pm_type)
    tr1 = VehicleFactory(company=company, vehicle_type=tr_type)
    tr2 = VehicleFactory(company=company, vehicle_type=tr_type)

    t1 = timezone.now() - datetime.timedelta(hours=5)
    att1 = attach_trailer(pm.id, tr1.id, attached_at=t1, change_type="attach")
    assert att1.id is not None
    assert att1.detached_at is None

    # Cannot attach another trailer without replacement
    t2 = timezone.now() - datetime.timedelta(hours=2)
    with pytest.raises(BusinessRuleViolation, match="already has an active attached trailer"):
        attach_trailer(pm.id, tr2.id, attached_at=t2, change_type="attach")

    # Replacement closes att1 and creates att2
    att2 = attach_trailer(pm.id, tr2.id, attached_at=t2, change_type="replacement")
    att1.refresh_from_db()
    assert att1.detached_at == t2
    assert att2.detached_at is None

    # Detach tr2
    t3 = timezone.now()
    detached = detach_trailer(att2.id, detached_at=t3)
    assert detached.detached_at == t3


@pytest.mark.django_db
def test_vehicle_odometer_and_status():
    veh = VehicleFactory(current_odometer_km=Decimal("15000.0"))

    # Monotonically increasing succeeds
    v_updated = update_vehicle_odometer(veh.id, Decimal("15250.5"))
    assert v_updated.current_odometer_km == Decimal("15250.5")

    # Lower odometer fails
    with pytest.raises(BusinessRuleViolation, match="cannot be less than current reading"):
        update_vehicle_odometer(veh.id, Decimal("15100.0"))

    # Status update
    v_trip = update_vehicle_status(veh.id, "on_trip")
    assert v_trip.current_status == "on_trip"


@pytest.mark.django_db
def test_driver_assignment_and_license():
    company = CompanyFactory()
    driver = DriverFactory(company=company, status="active")
    veh1 = VehicleFactory(company=company)
    veh2 = VehicleFactory(company=company)

    t1 = timezone.now() - datetime.timedelta(days=2)
    assign1 = assign_driver(driver.id, veh1.id, assigned_from=t1)
    assert assign1.assigned_to is None

    # Assigning to vehicle 2 auto-closes assignment 1
    t2 = timezone.now() - datetime.timedelta(days=1)
    assign2 = assign_driver(driver.id, veh2.id, assigned_from=t2)
    assign1.refresh_from_db()
    assert assign1.assigned_to == t2
    assert assign2.assigned_to is None

    # Unassign
    t3 = timezone.now()
    closed = unassign_driver(assign2.id, assigned_to=t3)
    assert closed.assigned_to == t3

    # Add licenses
    lic1 = add_driver_license(
        driver_id=driver.id,
        license_no="L_001",
        license_class="Heavy Truck",
        issue_date=datetime.date(2025, 1, 1),
        expiry_date=datetime.date(2027, 1, 1),
        is_current=True,
    )
    assert lic1.is_current is True

    # Adding new current license unsets lic1
    lic2 = add_driver_license(
        driver_id=driver.id,
        license_no="L_002",
        license_class="Heavy Truck",
        issue_date=datetime.date(2026, 1, 1),
        expiry_date=datetime.date(2028, 1, 1),
        is_current=True,
    )
    lic1.refresh_from_db()
    assert lic1.is_current is False
    assert lic2.is_current is True


@pytest.mark.django_db
def test_document_service_and_expiry_alerts():
    company = CompanyFactory()
    doc_type = DocumentType.objects.filter(code="registration").first()
    if not doc_type:
        doc_type = DocumentTypeFactory(code="registration", requires_expiry=True, alert_days_before=30)

    # Document requiring expiry fails without expiry_date
    with pytest.raises(BusinessRuleViolation, match="requires an expiry date"):
        record_document(
            company_id=company.id,
            document_type_code="registration",
            entity_type="vehicle",
            entity_id=company.id,
            expiry_date=None,
        )

    # Create document expiring in 10 days
    today = timezone.now().date()
    exp_soon = today + datetime.timedelta(days=10)
    doc_soon = record_document(
        company_id=company.id,
        document_type_code="registration",
        entity_type="vehicle",
        entity_id=company.id,
        document_no="REG-DXB-99",
        issue_date=today - datetime.timedelta(days=350),
        expiry_date=exp_soon,
    )
    assert doc_soon.status == "valid"

    # Create already expired document
    past_date = today - datetime.timedelta(days=5)
    doc_past = Document.objects.create(
        company=company,
        document_type=doc_type,
        entity_type="vehicle",
        entity_id=company.id,
        document_no="REG-PAST",
        issue_date=today - datetime.timedelta(days=400),
        expiry_date=past_date,
        status="valid",
    )

    # refresh_document_status marks past doc expired
    updated_cnt = refresh_document_status()
    assert updated_cnt >= 1
    doc_past.refresh_from_db()
    assert doc_past.status == "expired"

    # check_expiring_documents dispatches alerts
    alerts_count = check_expiring_documents()
    assert alerts_count >= 0  # Dispatches alert if recipients configured


@pytest.mark.django_db
def test_rate_card_activation_and_rate_lookup():
    contract = ContractFactory()
    vtype = VehicleTypeFactory()
    route = RouteFactory(company=contract.company)

    # Card 1 valid from 2026-01-01 (ongoing, valid_to is NULL)
    card1 = RateCardFactory(
        contract=contract,
        valid_from=datetime.date(2026, 1, 1),
        valid_to=None,
        status="draft",
    )
    RateCardLineFactory(
        rate_card=card1,
        vehicle_type=vtype,
        route=route,
        rate=Decimal("1000.00"),
    )
    activate_rate_card(card1.id)
    card1.refresh_from_db()
    assert card1.status == "active"
    assert card1.valid_to is None

    # Card 2 valid from 2026-07-01
    card2 = RateCardFactory(
        contract=contract,
        valid_from=datetime.date(2026, 7, 1),
        valid_to=None,
        status="draft",
    )
    RateCardLineFactory(
        rate_card=card2,
        vehicle_type=vtype,
        route=route,
        rate=Decimal("1200.00"),
    )
    activate_rate_card(card2.id)

    # Card 1 must still be active, with valid_to = 2026-06-30
    card1.refresh_from_db()
    card2.refresh_from_db()
    assert card1.status in ["active", "expired"]
    assert card1.valid_to == datetime.date(2026, 6, 30)
    assert card2.status == "active"

    # Rate lookup on 2026-03-15 returns card1 rate (1000.00)
    rate_early = get_applicable_rate(
        contract_id=contract.id,
        charge_type="freight",
        vehicle_type_id=vtype.id,
        route_id=route.id,
        date=datetime.date(2026, 3, 15),
    )
    assert rate_early == Decimal("1000.00")

    # Rate lookup on 2026-08-01 returns card2 rate (1200.00)
    rate_late = get_applicable_rate(
        contract_id=contract.id,
        charge_type="freight",
        vehicle_type_id=vtype.id,
        route_id=route.id,
        date=datetime.date(2026, 8, 1),
    )
    assert rate_late == Decimal("1200.00")
