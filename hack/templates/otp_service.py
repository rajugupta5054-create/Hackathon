import random
import time
import hashlib

OTP_EXPIRY = 120   # seconds
MAX_ATTEMPTS = 3

otp_store = {}

def generate_otp(mobile):

    otp = str(random.randint(100000, 999999))

    hashed_otp = hashlib.sha256(otp.encode()).hexdigest()

    otp_store[mobile] = {
        "otp": hashed_otp,
        "time": time.time(),
        "attempts": 0
    }

    return otp


def verify_otp(mobile, user_otp):

    if mobile not in otp_store:
        return False, "OTP not found"

    data = otp_store[mobile]

    if time.time() - data["time"] > OTP_EXPIRY:
        del otp_store[mobile]
        return False, "OTP expired"

    if data["attempts"] >= MAX_ATTEMPTS:
        del otp_store[mobile]
        return False, "Too many attempts"

    hashed_input = hashlib.sha256(user_otp.encode()).hexdigest()

    if hashed_input == data["otp"]:
        del otp_store[mobile]
        return True, "OTP verified"

    data["attempts"] += 1
    return False, "Invalid OTP"