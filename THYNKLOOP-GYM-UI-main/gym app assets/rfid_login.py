import time
from mfrc522 import SimpleMFRC522
import RPi.GPIO as GPIO
from firebase_auth import db, login

GPIO.setwarnings(False)

last_uid = None
last_scan_time = 0


def check_rfid_user():
    global last_uid, last_scan_time

    reader = None

    try:
        # Create fresh reader every scan
        reader = SimpleMFRC522()

        try:
            uid = reader.read_id_no_block()
        except Exception as e:
            print("[RFID READ ERROR]", e)
            return None

        if uid is None:
            return None

        uid = str(uid).strip()

        current_time = time.time()

        # prevent duplicate scans
        if uid == last_uid and (current_time - last_scan_time) < 3:
            return None

        last_uid = uid
        last_scan_time = current_time

        print(f"[RFID] Card scanned: {uid}")

        # Firebase fetch
        user_data = db.child("employees").child(uid).get().val()

        print("[DEBUG Firebase user]:", user_data)

        if not user_data:
            print("[RFID] Card not registered")
            return None

        name = user_data.get("name", "User")
        email = user_data.get("email", "")
        password = user_data.get("password", "")

        local_id = uid
        id_token = ""

        # Firebase auth login
        if email and password:
            firebase_user = login(email, password)

            if firebase_user:
                local_id = firebase_user.get("localId", uid)
                id_token = firebase_user.get("idToken", "")
                email = firebase_user.get("email", email)
        final_user = {
            "uid": local_id,
            "localId": local_id,
            "username": name,
            "name": name,
            "role": user_data.get("role", "member"),
            "email": email if email else f"{uid}@rfid.local",
            "idToken": id_token,
            "rfid_uid": uid
        }
        print(f"[RFID SUCCESS] Welcome {name}")

        return final_user

    except Exception as e:
        print("[RFID ERROR]", e)
        return None

    finally:
        try:
            GPIO.cleanup()
        except Exception:
            pass


def cleanup_rfid():
    try:
        GPIO.cleanup()
    except Exception:
        pass