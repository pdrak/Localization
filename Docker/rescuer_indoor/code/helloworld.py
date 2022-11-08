from open_gopro import GoPro # IMPORTANT gopro.py (open-gopro==0.11.0) comment-out lines 365-369. Also, add logging.disable() in the beggining of the script.
from goprocam import GoProCamera # IMPORTANT GoProCamera.py (goprocam==4.2.0) comment-out line 923.

goproCamera = GoProCamera.GoPro()
goproCamera.downloadLastMedia(goproCamera.take_photo(timer=0), "testing.png")

print("Libraries import test success!")