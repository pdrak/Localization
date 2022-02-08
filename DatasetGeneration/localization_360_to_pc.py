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

import cv2
import torch
import grid
import cartesian
from plyfile import PlyData, PlyElement

def main(args):
    in_color = cv2.cvtColor(cv2.imread(args.in_color, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
    in_depth = cv2.imread(args.in_depth, cv2.IMREAD_ANYDEPTH)
    img_h = in_color.shape[0]
    img_w = in_color.shape[1]

    if in_color.shape[2] != 3:
        print("color image must have 3 channels!")
        return
    if in_color.shape[0] != in_depth.shape[0] or in_color.shape[1] != in_depth.shape[1]:
        print("color and depth images must have same dimensions!")
        return

    sgrid = grid.create_spherical_grid(img_w)
    room_xyz = cartesian.coords_3d(sgrid, torch.from_numpy(in_depth).clip(0, args.max_valid_depth))
    room_xyz = room_xyz.float().numpy().squeeze(0)
    room_xyz = np.transpose(room_xyz, (1,2,0)).reshape(-1, 3)

    room_rgb = in_color.reshape(-1, 3)

    vertex = np.concatenate((room_xyz, room_rgb), axis=1)
    vertex = np.array([tuple(i) for i in vertex], dtype=[('x', 'f4'), ('y', 'f4'), ('z', 'f4'), ('red', 'u1'), ('green', 'u1'), ('blue', 'u1')])

    el = PlyElement.describe(vertex, 'vertex')
    PlyData([el], text=False).write(args.out_ply + ".ply")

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
    parser.add_argument("--in_color", required=True, help="path of input color 360")
    parser.add_argument("--in_depth", required=True, help="path of input depth 360")
    parser.add_argument("--out_ply", required=True, help="path of output pointcloud")
    parser.add_argument("--max_valid_depth", default=50.0, type=float, help="max valid value of input depth image (m)")

    args = parser.parse_args()
    if args.output_dir: mkdir(args.output_dir)
    LOGGER_SAVE_FMT = f"localization_360_to_pc"
    logger = setup_logger(name="logger", save_dir=args.output_dir, filename=f"{LOGGER_SAVE_FMT}.log")
    print("\nSTART!\nArguments:{}".format(pprint.pformat(args.__dict__)))
    logger.info("\nSTART!\nArguments:{}".format(pprint.pformat(args.__dict__)))
    start_time = time.time()

    main(args)