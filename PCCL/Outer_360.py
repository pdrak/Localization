from goprocam import GoProCamera, constants

goproCamera = GoProCamera.GoPro()
goproCamera.downloadLastMedia(goproCamera.take_photo(), custom_filename='nice_photo.jpg')

pass