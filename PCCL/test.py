import time
import logging
import argparse
from pathlib import Path
from typing import Optional

from open_gopro import GoPro, Params
from open_gopro.util import setup_logging, add_cli_args_and_parse

logger = logging.getLogger(__name__)

def main(args: argparse.Namespace) -> None:
    global logger
    logger = setup_logging(logger, args.log)

    gopro: Optional[GoPro] = None
    try:
        with GoPro(args.identifier, wifi_interface=args.wifi_interface, sudo_password=args.password) as gopro:
            # Turn off the shutter if we are currently encoding
            if gopro.is_encoding:
                gopro.ble_command.set_shutter(Params.Shutter.OFF)

            #gopro.ble_command.set_turbo_mode(False)

            print("Starting the preview stream...")
            #breakpoint here for max , otherwise it breaks. 
            assert gopro.wifi_command.stop_preview_stream().is_ok
            assert gopro.wifi_command.start_preview_stream().is_ok

            print("Launching VLC...")
            # threading.Thread(target=launch_vlc, args=(args.vlc,), daemon=True).start()

            print("Success!! :smiley: Stream has been enabled. VLC is viewing it at udp://@:8554")
            print("Send keyboard interrupt to exit.")

            while True:
                time.sleep(0.2)

    except KeyboardInterrupt:
        print("Received keyboard interrupt. Shutting down...")
    if gopro:
        gopro.close()
    print("Exiting...")


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Connect to a GoPro camera, enable the preview stream, then open VLC to view it."
    )
    parser.add_argument(
        "-v",
        "--vlc",
        type=Path,
        help="VLC location. If not set, the location will attempt to be automatically discovered.",
        default="C:\ProgramData\Microsoft\Windows\Start Menu\Programs\VideoLAN\VLC media player.lnk",
    )
    return add_cli_args_and_parse(parser)


# Needed for poetry scripts defined in pyproject.toml
def entrypoint() -> None:
    main(parse_arguments())


if __name__ == "__main__":
    entrypoint()