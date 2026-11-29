import os

DEV_TEST_MODE = os.getenv("DEV_TEST_MODE", "false").strip().lower() in {
    "1",
    "true",
    "yes",
}

TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
TWILIO_PHONE_NUMBER = os.getenv("TWILIO_PHONE_NUMBER", "")
NGROK_BASE_URL = os.getenv("PUBLIC_BASE_URL", "")
