import io
from decimal import Decimal


def _draw_label_page(p, parcel, inch, code128):
    """Draws a single 4x6 inch thermal shipping label page onto a ReportLab canvas."""
    # Header / Branding
    p.setFont("Helvetica-Bold", 14)
    p.drawString(0.3 * inch, 5.6 * inch, "MOMENTUM COURIER EXPRESS")
    p.setFont("Helvetica", 9)
    origin_name = parcel.origin_branch.name if parcel.origin_branch else "Main Branch"
    dest_name = parcel.destination_city.name if parcel.destination_city else "Unknown City"
    p.drawString(0.3 * inch, 5.4 * inch, f"Origin: {origin_name} | Dest: {dest_name}")
    p.line(0.3 * inch, 5.3 * inch, 3.7 * inch, 5.3 * inch)

    # Barcode representation
    try:
        barcode = code128.Code128(parcel.tracking_number, barHeight=0.55 * inch, barWidth=1.2)
        barcode.drawOn(p, 0.4 * inch, 4.5 * inch)
    except Exception:
        p.setFont("Helvetica-Bold", 16)
        p.drawCentredString(2.0 * inch, 4.6 * inch, f"* {parcel.tracking_number} *")

    p.setFont("Helvetica-Bold", 11)
    p.drawCentredString(2.0 * inch, 4.25 * inch, parcel.tracking_number)
    p.line(0.3 * inch, 4.15 * inch, 3.7 * inch, 4.15 * inch)

    # COD Cash Box (Prominent display for courier riders)
    cod_amt = Decimal(str(parcel.cod_amount))
    if cod_amt > Decimal("0.00"):
        p.setFillColorRGB(0.9, 0.9, 0.9)
        p.rect(0.3 * inch, 3.45 * inch, 3.4 * inch, 0.6 * inch, fill=True, stroke=True)
        p.setFillColorRGB(0, 0, 0)
        p.setFont("Helvetica-Bold", 14)
        p.drawCentredString(2.0 * inch, 3.65 * inch, f"CASH TO COLLECT: PKR {cod_amt:,.2f}")
    else:
        p.setFillColorRGB(0.95, 0.95, 0.95)
        p.rect(0.3 * inch, 3.45 * inch, 3.4 * inch, 0.6 * inch, fill=True, stroke=True)
        p.setFillColorRGB(0, 0, 0)
        p.setFont("Helvetica-Bold", 12)
        p.drawCentredString(2.0 * inch, 3.65 * inch, "PREPAID - DO NOT COLLECT CASH")

    p.line(0.3 * inch, 3.35 * inch, 3.7 * inch, 3.35 * inch)

    # Consignee Details (Destination)
    p.setFont("Helvetica-Bold", 10)
    p.drawString(0.3 * inch, 3.15 * inch, "DELIVER TO (CONSIGNEE):")
    p.setFont("Helvetica-Bold", 12)
    p.drawString(0.3 * inch, 2.95 * inch, parcel.consignee_name)
    p.setFont("Helvetica-Bold", 11)
    p.drawString(0.3 * inch, 2.75 * inch, f"Phone: {parcel.consignee_phone}")

    # Wrapped address
    text_obj = p.beginText(0.3 * inch, 2.55 * inch)
    text_obj.setFont("Helvetica", 9)
    address_lines = parcel.consignee_address.replace("\r", "").split("\n")
    for line in address_lines[:4]:
        text_obj.textLine(line[:48])
    p.drawText(text_obj)

    p.line(0.3 * inch, 1.7 * inch, 3.7 * inch, 1.7 * inch)

    # Shipper Information & Consignment Attributes
    shipper_name = parcel.shipper.name if parcel.shipper else "Standard Client"
    p.setFont("Helvetica-Bold", 9)
    p.drawString(0.3 * inch, 1.5 * inch, f"Shipper: {shipper_name[:36]}")
    p.setFont("Helvetica", 8)
    p.drawString(
        0.3 * inch,
        1.3 * inch,
        f"Pieces: {parcel.pieces} | Chargeable Wt: {parcel.chargeable_weight_kg} kg | Ref: {parcel.merchant_reference_no or 'N/A'}",
    )
    if parcel.special_instructions:
        p.drawString(0.3 * inch, 1.1 * inch, f"Instructions: {parcel.special_instructions[:45]}")

    # Footer
    p.setFont("Helvetica-Oblique", 7)
    p.drawCentredString(2.0 * inch, 0.3 * inch, "Momentum Logistics ERP 2.0 — Courier Express Systems")
    p.showPage()


def generate_thermal_label_pdf(parcel) -> bytes:
    """
    Generates standard 4x6 inch (100x150mm) PDF shipping label with Code128 barcode.
    Suitable for Zebra, Xprinter, and all standard thermal label printers.
    """
    return generate_batch_thermal_labels_pdf([parcel])


def generate_batch_thermal_labels_pdf(parcels) -> bytes:
    """
    Generates a single multi-page 4x6 inch PDF containing thermal shipping labels for all given parcels.
    """
    try:
        from reportlab.lib.units import inch
        from reportlab.pdfgen import canvas
        from reportlab.graphics.barcode import code128
    except ImportError as e:
        raise RuntimeError("ReportLab library is required to generate thermal PDF labels. Install with: pip install reportlab") from e

    buffer = io.BytesIO()
    p = canvas.Canvas(buffer, pagesize=(4.0 * inch, 6.0 * inch))

    for parcel in parcels:
        _draw_label_page(p, parcel, inch, code128)

    p.save()
    buffer.seek(0)
    return buffer.getvalue()
