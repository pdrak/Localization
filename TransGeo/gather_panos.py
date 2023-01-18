################################
### CERTH Drakoulis
################################
import os
import errno
from configargparse import ArgumentParser
from open_gopro import GoPro # IMPORTANT gopro.py (open-gopro==0.11.0) comment-out lines 365-369. Also, add logging.disable() in the beggining of the script.
from goprocam import GoProCamera # GoProCamera.py (goprocam==4.2.0) comment-out line 923 to disable path prints.


def mkdir(path:str):
    try:
        os.makedirs(path)
    except OSError as e:
        if e.errno != errno.EEXIST: raise ValueError("Invalid output path!")


if __name__ == "__main__":
    
    # Parse arguments
    script_name = os.path.basename(__file__)
    parser = ArgumentParser(description = script_name)
    parser.add_argument("--config", is_config_file=True, help="config file")
    parser.add_argument("--output_panos", required=True, help="path where the panos will be stored")
    parser.add_argument("--max_frames", default=1000000000, type=int, help="max count of images to capture")
    args = parser.parse_args()

    if args.output_panos: mkdir(args.output_panos)

    # Connect to camera
    gopro = GoPro()
    gopro.open()
    goproCamera = GoProCamera.GoPro()

    # Core loop
    frame_count = 1
    while frame_count < args.max_frames:

        # Capture image
        print("\n" + str(frame_count) + ": IMAGE CAPTURING AND DOWNLOADING...")
        goproCamera.downloadLastMedia(goproCamera.take_photo(timer=0),
            os.path.join(args.output_panos, str(frame_count) + ".jpg"))
        print("\tIMAGE CAPTURED AND DOWNLOADED")

        # Prepare for next frame
        frame_count += 1