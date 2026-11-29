import logging
from decimal import Decimal
import requests
from django.conf import settings
from apps.courier.models import Parcel

try:
    from celery import shared_task
except ImportError:
    # Graceful fallback if celery is not installed in lightweight environments
    def shared_task(*args, **kwargs):
        def decorator(func):
            return func
        return decorator

logger = logging.getLogger(__name__)


def build_out_for_delivery_message(
    tracking_number: str,
    consignee_name: str,
    merchant_name: str,
    rider_name: str,
    rider_phone: str,
    cod_amount: Decimal,
) -> str:
    """Builds standardized SMS/WhatsApp notification message for Out for Delivery."""
    msg = (
        f"Dear {consignee_name or 'Customer'}, your parcel #{tracking_number} from "
        f"{merchant_name} is OUT FOR DELIVERY today with rider {rider_name} "
        f"(Phone: {rider_phone or 'N/A'})."
    )
    if Decimal(str(cod_amount or "0.00")) > Decimal("0.00"):
        msg += f" Please keep cash PKR {Decimal(str(cod_amount)):,.0f} ready."
    return msg


@shared_task(rate_limit="20/m")
def send_out_for_delivery_notification(parcel_id: str, rider_name: str, rider_phone: str):
    """
    Sends automated SMS & WhatsApp notification to consignee when parcel status
    transitions to out_for_delivery.
    """
    try:
        parcel = Parcel.objects.select_related("shipper").get(id=parcel_id)
        if not parcel.consignee_phone:
            return

        merchant_name = parcel.shipper.name if parcel.shipper else "Momentum Merchant"
        msg = build_out_for_delivery_message(
            tracking_number=parcel.tracking_number,
            consignee_name=parcel.consignee_name,
            merchant_name=merchant_name,
            rider_name=rider_name,
            rider_phone=rider_phone,
            cod_amount=parcel.cod_amount,
        )

        sms_gateway_url = getattr(settings, "SMS_GATEWAY_URL", None)
        sms_api_key = getattr(settings, "SMS_GATEWAY_API_KEY", None)
        if sms_gateway_url:
            requests.post(
                sms_gateway_url,
                json={"to": parcel.consignee_phone, "message": msg},
                headers={"Authorization": f"Bearer {sms_api_key}"} if sms_api_key else {},
                timeout=5,
            )

        logger.info(f"Dispatched Out-for-Delivery SMS/WhatsApp to {parcel.consignee_phone}: {msg}")
    except Parcel.DoesNotExist:
        logger.error(f"Parcel {parcel_id} not found for notification.")
    except Exception as exc:
        logger.warning(f"Notification dispatch skipped/failed for parcel {parcel_id}: {exc}")
