'''
    X = Right axis
    Y = Up axis
    Z = Forward axis
'''
import os
import errno
import logging
import pprint
import time
import datetime
from configargparse import ArgumentParser
import glob
import tqdm
import numpy as np

def main(args):
    

    total_time = time.time() - start_time
    total_time_str = str(datetime.timedelta(seconds=int(total_time)))
    print("\nTotal time: {}\nFINISHED!".format(total_time_str))
    logger.info("\nTotal time: {}\nFINISHED!".format(total_time_str))
    pass

def mkdir(path:str):
    try:
        os.makedirs(path)
    except OSError as e:
        if e.errno != errno.EEXIST:
            raise ValueError("Invalid output path!")

def setup_logger(name:str, save_dir:str, filename:str):
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)
    formatter = logging.Formatter("%(asctime)s %(name)s %(levelname)s: %(message)s")
    if save_dir:
        fh = logging.FileHandler(os.path.join(save_dir, filename))
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(formatter)
        logger.addHandler(fh)
    return logger

if __name__ == "__main__":
    parser = ArgumentParser(description="")

    parser.add_argument("-c", "--config", is_config_file=True, help="config file")
    parser.add_argument("--output_dir", required=True, help="path where to save output files")

    args = parser.parse_args()
    if args.output_dir: mkdir(args.output_dir)
    LOGGER_SAVE_FMT = f"pccl"
    logger = setup_logger(name="logger", save_dir=args.output_dir, filename=f"{LOGGER_SAVE_FMT}.log")
    print("\nSTART!\nArguments:{}".format(pprint.pformat(args.__dict__)))
    logger.info("\nSTART!\nArguments:{}".format(pprint.pformat(args.__dict__)))
    start_time = time.time()

    main(args)