from mfrc522 import SimpleMFRC522
import RPi.GPIO as GPIO

reader = SimpleMFRC522()

try:
    print("Tap RFID card...")
    uid, text = reader.read()
    print("Card UID:", uid)
    print("Card Text:", text)
finally:
    GPIO.cleanup()
