import os
from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException

TWILIO_ACCOUNT_SID = "YOUR_TWILIO_ACCOUNT_SID"
TWILIO_AUTH_TOKEN = "YOUR_TWILIO_AUTH_TOKEN"
TWILIO_FROM_NUMBER = "YOUR_TWILIO_FROM_NUMBER"
MOBILE = "YOUR_MOBILE"

try:
    print("Testing Twilio with SID:", TWILIO_ACCOUNT_SID)
    client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
    to_number = f"+91{MOBILE}"
    print("Sending to:", to_number, "from:", TWILIO_FROM_NUMBER)
    message = client.messages.create(
        body="Your test OTP is 123456.",
        from_=TWILIO_FROM_NUMBER.strip(),
        to=to_number
    )
    print("Success! SID:", message.sid)
except TwilioRestException as exc:
    print("Twilio Exception:", exc)
except Exception as exc:
    print("Exception:", exc)
