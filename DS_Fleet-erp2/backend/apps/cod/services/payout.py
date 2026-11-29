import io
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.cod.models import MerchantPayout, MerchantPayoutItem, PayoutStatus
from apps.courier.models import Parcel, ParcelStatus, PaymentStatus
from apps.finance.models import (
    FinancialPosting,
    FinancialPostingLine,
    FinancialPostingSourceType,
    FinancialPostingStatus,
    GLAccount,
    GLAccountType,
)
from apps.platform.models import Currency
from apps.platform.services.number_sequence_service import get_next_number


def _get_or_create_cod_gl_accounts(company):
    """Ensures required Courier COD GL Accounts exist for double-entry ledger postings."""
    cod_payable, _ = GLAccount.objects.get_or_create(
        company=company,
        account_code="2100-COD",
        defaults={"name": "Merchant COD Payable Account", "account_type": GLAccountType.LIABILITY},
    )
    bank_account, _ = GLAccount.objects.get_or_create(
        company=company,
        account_code="1010-BANK",
        defaults={"name": "Company Bank Account", "account_type": GLAccountType.ASSET},
    )
    freight_rev, _ = GLAccount.objects.get_or_create(
        company=company,
        account_code="4010-REV",
        defaults={"name": "Courier Freight Revenue Account", "account_type": GLAccountType.REVENUE},
    )
    return cod_payable, bank_account, freight_rev


def calculate_merchant_payout_preview(merchant_customer) -> dict:
    """Computes net remittable COD balance for a merchant from DEPOSITED delivered parcels."""
    eligible_parcels = Parcel.objects.filter(
        shipper=merchant_customer,
        status=ParcelStatus.DELIVERED,
        payment_status=PaymentStatus.DEPOSITED,
    )

    gross_cod = Decimal("0.00")
    freight_charges = Decimal("0.00")
    cod_fees = Decimal("0.00")
    return_charges = Decimal("0.00")
    count = 0

    for p in eligible_parcels:
        gross_cod += p.cod_amount
        freight_charges += p.delivery_fee
        cod_fees += p.cod_fee
        count += 1

    net_payable = gross_cod - (freight_charges + cod_fees + return_charges)
    return {
        "merchant_id": str(merchant_customer.id),
        "merchant_name": merchant_customer.name,
        "parcel_count": count,
        "gross_cod_amount": float(gross_cod),
        "total_freight_charges": float(freight_charges),
        "total_cod_fees": float(cod_fees),
        "total_return_charges": float(return_charges),
        "net_payable_amount": float(max(Decimal("0.00"), net_payable)),
    }


def generate_merchant_payout(
    company,
    merchant_customer,
    created_by=None,
    bank_reference: str = "",
) -> MerchantPayout:
    """
    Settles all DEPOSITED COD parcels for a merchant, creates a MerchantPayout record,
    marks parcels REMITTED, and posts balanced double-entry journal lines into FinancialPosting.
    """
    with transaction.atomic():
        eligible_parcels = list(
            Parcel.objects.select_for_update().filter(
                shipper=merchant_customer,
                status=ParcelStatus.DELIVERED,
                payment_status=PaymentStatus.DEPOSITED,
            )
        )
        if not eligible_parcels:
            raise ValidationError(f"No deposited COD parcels eligible for payout for merchant '{merchant_customer.name}'.")

        payout_no = get_next_number(company, "COD")
        if not payout_no:
            count = MerchantPayout.objects.filter(company=company).count() + 1
            payout_no = f"PAY-{timezone.now().strftime('%Y%m')}-{count:05d}"

        gross_cod = Decimal("0.00")
        total_freight = Decimal("0.00")
        total_cod_fees = Decimal("0.00")
        total_return = Decimal("0.00")

        for p in eligible_parcels:
            gross_cod += p.cod_amount
            total_freight += p.delivery_fee
            total_cod_fees += p.cod_fee

        total_deductions = total_freight + total_cod_fees + total_return
        net_payable = max(Decimal("0.00"), gross_cod - total_deductions)

        payout = MerchantPayout.objects.create(
            company=company,
            merchant=merchant_customer,
            payout_no=payout_no,
            gross_cod_amount=gross_cod,
            total_freight_charges=total_freight,
            total_cod_fees=total_cod_fees,
            total_return_charges=total_return,
            net_payable_amount=net_payable,
            parcel_count=len(eligible_parcels),
            status=PayoutStatus.PAID,
            bank_reference=(bank_reference or f"IBFT-{payout_no}").strip(),
            paid_at=timezone.now(),
            created_by=created_by,
        )

        payout_items = []
        for p in eligible_parcels:
            item_net = p.cod_amount - (p.delivery_fee + p.cod_fee)
            payout_items.append(
                MerchantPayoutItem(
                    payout=payout,
                    parcel=p,
                    cod_amount=p.cod_amount,
                    freight_charge=p.delivery_fee,
                    cod_fee=p.cod_fee,
                    return_charge=Decimal("0.00"),
                    net_amount=item_net,
                )
            )
            p.payment_status = PaymentStatus.REMITTED
            p.save(update_fields=["payment_status", "updated_at"])

        MerchantPayoutItem.objects.bulk_create(payout_items)

        # Post balanced double-entry journal to General Ledger (FinancialPosting)
        if gross_cod > Decimal("0.00"):
            currency = Currency.objects.filter(code="PKR").first() or Currency.objects.first()
            if currency:
                cod_payable_acc, bank_acc, revenue_acc = _get_or_create_cod_gl_accounts(company)
                posting = FinancialPosting.objects.create(
                    company=company,
                    posting_no=f"GL-{payout.payout_no}",
                    source_type=FinancialPostingSourceType.INVOICE,
                    source_id=payout.id,
                    posting_date=timezone.now().date(),
                    currency=currency,
                    total_debit=gross_cod,
                    total_credit=gross_cod,
                    status=FinancialPostingStatus.PENDING,
                )

                # Debit: Merchant COD Payable Account
                FinancialPostingLine.objects.create(
                    financial_posting=posting,
                    gl_account=cod_payable_acc,
                    customer=merchant_customer,
                    debit=gross_cod,
                    credit=Decimal("0.00"),
                    description=f"COD Payable cleared for {payout.payout_no}",
                )

                # Credit: Company Bank Account (Net Remittance)
                if net_payable > Decimal("0.00"):
                    FinancialPostingLine.objects.create(
                        financial_posting=posting,
                        gl_account=bank_acc,
                        customer=merchant_customer,
                        debit=Decimal("0.00"),
                        credit=net_payable,
                        description=f"Bank IBFT payout {payout.bank_reference}",
                    )

                # Credit: Courier Freight Revenue Account (Freight + COD Fees + Return Charges)
                if total_deductions > Decimal("0.00"):
                    FinancialPostingLine.objects.create(
                        financial_posting=posting,
                        gl_account=revenue_acc,
                        customer=merchant_customer,
                        debit=Decimal("0.00"),
                        credit=total_deductions,
                        description=f"Courier freight & COD fees deducted on {payout.payout_no}",
                    )

                payout.financial_posting_id = posting.id
                payout.save(update_fields=["financial_posting_id", "updated_at"])

        return payout


def generate_remittance_advice_pdf(payout: MerchantPayout) -> bytes:
    """Generates an official A4 PDF Remittance Advice statement for a merchant COD payout."""
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import inch
        from reportlab.pdfgen import canvas
    except ImportError as e:
        raise RuntimeError("ReportLab library is required for PDF Remittance Advice.") from e

    buffer = io.BytesIO()
    p = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    # Header
    p.setFont("Helvetica-Bold", 16)
    p.drawString(0.7 * inch, height - 0.8 * inch, "MOMENTUM COURIER EXPRESS")
    p.setFont("Helvetica-Bold", 12)
    p.drawString(0.7 * inch, height - 1.1 * inch, "OFFICIAL COD REMITTANCE ADVICE")
    p.line(0.7 * inch, height - 1.25 * inch, width - 0.7 * inch, height - 1.25 * inch)

    # Metadata
    y = height - 1.6 * inch
    p.setFont("Helvetica-Bold", 10)
    p.drawString(0.7 * inch, y, f"Payout Number: {payout.payout_no}")
    p.drawString(4.2 * inch, y, f"Date: {payout.paid_at.strftime('%Y-%m-%d') if payout.paid_at else 'N/A'}")
    y -= 0.25 * inch
    p.setFont("Helvetica", 10)
    p.drawString(0.7 * inch, y, f"Merchant: {payout.merchant.name}")
    p.drawString(4.2 * inch, y, f"Bank Ref: {payout.bank_reference or 'N/A'}")

    # Financial Summary Box
    y -= 0.5 * inch
    p.setFillColorRGB(0.94, 0.95, 0.98)
    p.rect(0.7 * inch, y - 1.35 * inch, width - 1.4 * inch, 1.45 * inch, fill=True, stroke=True)
    p.setFillColorRGB(0, 0, 0)

    p.setFont("Helvetica-Bold", 10)
    p.drawString(0.9 * inch, y - 0.25 * inch, f"Total Delivered Parcels Settled: {payout.parcel_count}")
    p.setFont("Helvetica", 10)
    p.drawString(0.9 * inch, y - 0.50 * inch, f"Gross COD Collected: PKR {payout.gross_cod_amount:,.2f}")
    p.drawString(0.9 * inch, y - 0.72 * inch, f"Less Freight Charges: PKR {payout.total_freight_charges:,.2f}")
    p.drawString(0.9 * inch, y - 0.94 * inch, f"Less COD & Return Fees: PKR {(payout.total_cod_fees + payout.total_return_charges):,.2f}")

    p.setFont("Helvetica-Bold", 12)
    p.drawString(0.9 * inch, y - 1.22 * inch, f"NET REMITTANCE PAID: PKR {payout.net_payable_amount:,.2f}")

    # Itemized Consignments Table Header
    y -= 1.8 * inch
    p.setFont("Helvetica-Bold", 9)
    p.drawString(0.7 * inch, y, "Tracking #")
    p.drawString(2.3 * inch, y, "COD (PKR)")
    p.drawString(3.5 * inch, y, "Freight (PKR)")
    p.drawString(4.7 * inch, y, "COD Fee")
    p.drawString(5.9 * inch, y, "Net Payable")
    p.line(0.7 * inch, y - 0.08 * inch, width - 0.7 * inch, y - 0.08 * inch)

    y -= 0.28 * inch
    p.setFont("Helvetica", 8)
    for item in payout.items.select_related("parcel").all()[:35]:
        p.drawString(0.7 * inch, y, item.parcel.tracking_number)
        p.drawString(2.3 * inch, y, f"{item.cod_amount:,.2f}")
        p.drawString(3.5 * inch, y, f"{item.freight_charge:,.2f}")
        p.drawString(4.7 * inch, y, f"{item.cod_fee:,.2f}")
        p.drawString(5.9 * inch, y, f"{item.net_amount:,.2f}")
        y -= 0.2 * inch
        if y < 0.9 * inch:
            p.showPage()
            y = height - 0.8 * inch

    p.setFont("Helvetica-Oblique", 8)
    p.drawCentredString(width / 2, 0.4 * inch, "Momentum Logistics ERP 2.0 — Automated COD Financial Settlement")
    p.showPage()
    p.save()
    buffer.seek(0)
    return buffer.getvalue()
