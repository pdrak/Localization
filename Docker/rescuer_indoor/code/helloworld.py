from goprocam import GoProCamera # IMPORTANT GoProCamera.py (goprocam==4.2.0) comment-out line 923.

goproCamera = GoProCamera.GoPro()
goproCamera.downloadLastMedia(goproCamera.take_photo(timer=0), "testing.png")

print("Libraries import test success!")