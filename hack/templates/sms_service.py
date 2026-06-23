import requests

API_KEY = "YOUR_FAST2SMS_API_KEY"

def send_sms_otp(mobile, otp):

    url = "https://www.fast2sms.com/dev/bulkV2"

    params = {
        "authorization": API_KEY,
        "variables_values": otp,
        "route": "otp",
        "numbers": mobile
    }

    response = requests.get(url, params=params)

    return response.json()