import logging
import os
import re
from typing import List, Optional

import httpx
import requests

logger = logging.getLogger(__name__)


class WhatsAppConfigurationError(RuntimeError):
    pass


class WhatsAppDeliveryError(RuntimeError):
    pass


async def send_whatsapp_otp(
    phone_number: str,
    otp_code: str,
    account_type: str,
) -> None:
    """Send an OTP through Twilio's WhatsApp Messages REST API."""
    account_sid = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    auth_token = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    from_whatsapp = os.getenv("TWILIO_PHONE_NUMBER", "").strip()
    if not account_sid or not auth_token or not from_whatsapp:
        raise WhatsAppConfigurationError("Twilio WhatsApp credentials are missing.")
    if not re.fullmatch(r"whatsapp:\+\d{10,15}", from_whatsapp):
        raise WhatsAppConfigurationError(
            "TWILIO_PHONE_NUMBER must be a WhatsApp E.164 sender."
        )

    clean_phone = re.sub(r"[\s()-]", "", phone_number.strip())
    if re.fullmatch(r"\d{10}", clean_phone):
        clean_phone = f"+91{clean_phone}"
    elif not re.fullmatch(r"\+\d{10,15}", clean_phone):
        raise ValueError("Phone number must be a 10-digit Indian number or E.164.")

    url = (
        f"https://api.twilio.com/2010-04-01/Accounts/"
        f"{account_sid}/Messages.json"
    )
    data = {
        "From": from_whatsapp,
        "To": f"whatsapp:{clean_phone}",
        "Body": f"Your Tenali Gig {account_type} login OTP is: {otp_code}",
    }

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                url,
                data=data,
                auth=(account_sid, auth_token),
            )
            response.raise_for_status()
    except httpx.HTTPError as exc:
        raise WhatsAppDeliveryError("Twilio WhatsApp request failed.") from exc


def send_expo_push_notifications(
    push_tokens: List[str],
    title: str,
    message: str,
    data: Optional[dict] = None,
) -> None:
    """Send push notifications through Expo in batches of at most 100."""
    if not push_tokens:
        return

    safe_data = {}
    if data:
        for key, value in data.items():
            if isinstance(value, str) and len(value) > 1024:
                safe_data[key] = value[:100] + "...[REDACTED_LARGE_PAYLOAD]"
            else:
                safe_data[key] = value

    headers = {
        "Accept": "application/json",
        "Accept-encoding": "gzip, deflate",
        "Content-Type": "application/json",
    }

    messages = [
        {
            "to": token,
            "sound": "default",
            "title": title,
            "body": message,
            "data": safe_data,
        }
        for token in push_tokens
        if token.startswith("ExponentPushToken[")
    ]

    if not messages:
        return

    chunk_size = 100
    for offset in range(0, len(messages), chunk_size):
        chunk = messages[offset : offset + chunk_size]
        try:
            response = requests.post(
                "https://exp.host/--/api/v2/push/send",
                headers=headers,
                json=chunk,
                timeout=15,
            )
            response.raise_for_status()
            print(f"📡 Expo Push Response: {response.status_code} - {response.text}")
        except requests.RequestException:
            logger.exception(
                "Expo push request failed for batch starting at token %s",
                offset,
            )


async def send_sms_notification(phone: str, message: str):
    """
    Placeholder for Twilio / SMS Gateway.
    In production, this will fire the actual SMS.
    """
    try:
        # NOTE: Uncomment and add credentials when Twilio SMS is live
        # client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
        # message = client.messages.create(
        #     body=message,
        #     from_=TWILIO_PHONE_NUMBER,
        #     to=f"+91{phone}"
        # )
        print(f"✉️ [SMS TO {phone}]: {message}")
    except Exception as e:
        print(f"Failed to send SMS to {phone}: {e}")


async def send_status_update_alert(phone: str, role: str, status: str, notes: str = None):
    """
    Generates the appropriate message based on the user's new status.
    """
    if status == "APPROVED":
        msg = f"Great news! Your Tenali Gig {role} profile has been APPROVED. You can now access your dashboard."
    elif status == "REJECTED":
        msg = f"Update from Tenali Gig: Your {role} application was not approved. Please contact support for more details."
    elif status == "HOLD":
        msg = f"Alert: Your Tenali Gig {role} account has been temporarily SUSPENDED. Please check your app."
    elif status == "REQUIRES_CORRECTION":
        msg = f"Action Required: Your Tenali Gig {role} profile needs a fix. Note: {notes}. Please open the app to re-upload your documents."
    else:
        return # Do nothing for standard pending

    # Fire the SMS
    await send_sms_notification(phone, msg)
