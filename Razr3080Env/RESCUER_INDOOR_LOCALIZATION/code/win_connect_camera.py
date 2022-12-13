# IMPORTANT gopro.py (open-gopro==0.11.0) comment-out lines 365-369. Also, add logging.disable() in the beggining of the script.
from open_gopro import GoPro
print("Connecting to camera...")
gopro = GoPro()
gopro.open()
print("Connected to camera! You can close this window...")

