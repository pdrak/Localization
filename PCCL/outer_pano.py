'''
    X = Right axis
    Y = Down axis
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
import random

import cv2
import grid
import cartesian
from plyfile import PlyData, PlyElement
import torch
import csv
import torch.nn.functional as fn
import datetime
import sys
import time
import cv2
import pccl_pano_func
import argparse
from pathlib import Path
from typing import Optional
# from open_gopro import GoPro
# from open_gopro.util import add_cli_args_and_parse
# from goprocam import GoProCamera
import mqtt_loc

def time_from(start_time, description, logger, debug=True):
    end_time = time.time() - start_time
    delta_str = str(datetime.timedelta(milliseconds=end_time))
    if debug:
        print("\n" + description + ": " + delta_str)
        logger.info("\n" + description + ": " + delta_str)

def mkdir(path:str):
    try:
        os.makedirs(path)
    except OSError as e:
        if e.errno != errno.EEXIST: raise ValueError("Invalid output path!")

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

def connect_to_gopro(args: argparse.Namespace) -> None:
    gopro: Optional[GoPro] = None
    try:
        GoPro(args.identifier, wifi_interface=args.wifi_interface, sudo_password=args.password)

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


if __name__ == "__main__":
    script_name = os.path.basename(__file__)
    parser = ArgumentParser(description = script_name)
    parser.add_argument("--config", is_config_file=True, help="config file")
    parser.add_argument("--debug", action="store_true", help="save various intermediate files")
    parser.add_argument("--output_dir", required=True, help="path where to save output files")
    parser.add_argument("--seed", default=161053, type=int, help="rng seed")
    
    parser.add_argument("--save_init_poses", action="store_true", help="flag to save initial poses into a .ply")
    parser.add_argument("--show_projections", action="store_true", help="flag to show the rasterized pointcloud projections")
    parser.add_argument("--show_best_histo", action="store_true", help="flag to show the K best poses after histogram loss")
    parser.add_argument("--show_optimization", action="store_true", help="flag to view the optimization as it progresses")
    parser.add_argument("--torch_device", default="cuda", help="[\'cpu\' \'cuda\' \'cuda:0\' etc...]")
    parser.add_argument("--room_ply", required=True, help="path of input room colored pointcloud")
    parser.add_argument("--room_exr",
        help="path of input room's depth .exr. If it exists, it calculates the initial poses by sampling pixels on this image \
        instead of picking random locations inside the room pointcloud's bounding-box")
    parser.add_argument("--query_img", required=True, help="glob containing query image(s)")
    parser.add_argument("--query_img_poses", help="path to .csv file containing the poses of the query images")
    parser.add_argument("--max_valid_depth_m", default=10.0, type=float,
        help="max valid value of input depth image (in meters, valid only for creating initial poses with --room_exr)")
    parser.add_argument("--min_distance_from_end_m", default=1.0, type=float, help="min distance from ray's end or bounding-box \
        (for the bounding-box case, it means along the X (left-right) and Z (forward-backwards) axes)")
    parser.add_argument("--min_distance_between_poses_m", default=1.0, type=float, help="")
    parser.add_argument("--min_dist_from_floor_m", default=1.0, type=float, help="minimum acceptable distance from floor")
    parser.add_argument("--min_dist_from_ceiling_m", default=1.0, type=float, help="minimum acceptable distance from ceiling")
    parser.add_argument("--min_pitch_deg", default=0, type=float, help="look up-down")
    parser.add_argument("--max_pitch_deg", default=8.0, type=float, help="look up-down")
    parser.add_argument("--min_roll_deg", default=0, type=float, help="lean left-right")
    parser.add_argument("--max_roll_deg", default=8.0, type=float, help="lean left-right")
    parser.add_argument("--init_T", default=20, type=int, help="initial number of translations to test")
    parser.add_argument("--better_distribution", action="store_true",
        help="flag to sample from a distribution that mitigates the effect of outwards diminishing points density. \
        (valid only for creating initial poses with --room_exr)")
    parser.add_argument("--init_max_attempts", default=400, type=int, help="max attempts to find init_T-feasible translations")
    parser.add_argument("--init_views_per_T", default=8, type=int,
        help="how many views to take around the yaw-axis of each translation \n(one view every 360/init_views_per_T degrees)")
    parser.add_argument("--best_K", default=10, type=int, help="first stage's best(histogram) number of poses to keep")
    parser.add_argument("--histo_bin_size", default=2, type=int, help="histogram's bin size")
    parser.add_argument("--itters", default=150, type=int, help="gradient-descend max itterations per pose")
    parser.add_argument("--lr", default=0.05, type=float, help="initial learning-rate")
    parser.add_argument("--sampl_loss", default='L2', help="sampling loss type [\'L1\' \'L2\']")
    parser.add_argument("--constrained_optimization", action="store_true",
        help="flag to enforce optimized pose to fall inside the room's bounding-box")
    parser.add_argument("--penalty_factor", default=1000, type=float,
        help="loss penalty factor for bounding-box and rotation constraints. Applies only for --constrained_optimization")
    parser.add_argument("--scheduler", default='cos', help="scheduler type [\'no\' \'rop\' \'step\' \'cos\']")
    parser.add_argument("--rendering_width", default=512, type=int,
        help="rasterization / rendering opperations will be done in this resolution across the pipeline")
    parser.add_argument("--dilate_outs", action="store_true", help="flag to apply pixel dilation to all image outputs.")
    parser.add_argument("--full_histo", action="store_true", help="flag to calculate histrogram-loss for all the color channels. \
        By default, it calculates histogram only for the green color.")
    parser.add_argument("--green_opt", action="store_true", help="flag to calculate loss on the green channel only. \
        By default, it calculates loss on rgb.")
    parser.add_argument("--skip_histo", action="store_true", help="flag to skip histogram stage.")
    parser.add_argument("--init_point_xyz", nargs=3, type=float,
        help="list containing the coordinates of the center point around which the algorithm will search for random initial points (e.g. 3.1 -1.2 2.0).")
    parser.add_argument("--init_point_max_translation_m", default=2.0, type=float,
        help="max translation around the --init_point_xyz point to search for random initial points")

    args = parser.parse_args()
    if args.output_dir: mkdir(args.output_dir)
    device = torch.device("cpu") if not torch.cuda.is_available() else torch.device(args.torch_device)
    random.seed(args.seed)
    logger = setup_logger(name = "logger", save_dir = args.output_dir, filename = script_name + ".log")

    print("\nSTART!\n\nArguments:{}".format(pprint.pformat(args.__dict__)))
    logger.info("\nSTART!\n\nArguments:{}".format(pprint.pformat(args.__dict__)))
    tt = time.time()

    t0 = time.time()
    room_ply = np.array(PlyData.read(args.room_ply)["vertex"])
    #np.random.shuffle(room_ply)
    #room_ply = np.array_split(room_ply,1,axis=0)[0]
    room_xyz = np.stack((room_ply['x'],room_ply['y'],room_ply['z'],np.ones((room_ply.shape[0],),dtype=float)), axis=1).T
    room_bbox = {
        "x_min": room_xyz[0].min(),
        "x_max": room_xyz[0].max(),
        "y_min": room_xyz[1].min(),
        "y_max": room_xyz[1].max(),
        "z_min": room_xyz[2].min(),
        "z_max": room_xyz[2].max()
    }
    room_xyz = torch.tensor(room_xyz, dtype=torch.float32, device=device)
    room_rgb = np.stack((room_ply['red'],room_ply['green'],room_ply['blue']), axis=1)
    room_rgb = torch.tensor(room_rgb, dtype=torch.float32, device=device)
    time_from(t0, "Load Ply", logger)

    all_queries = glob.glob(args.query_img)

    # Create initial random poses
    t1 = time.time()
    if args.init_point_xyz:
        init_Poses = pccl_pano_func.initial_poses_around_a_point(room_bbox, args, device)
    elif args.room_exr:
        init_Poses = pccl_pano_func.initial_poses_from_exr(room_bbox, args, device)
    else:
        init_Poses = pccl_pano_func.initial_poses_from_pc(room_bbox, args, device)
    time_from(t1, "INITIAL POSES", logger, args.debug)

    if args.save_init_poses:
        vertex = np.array([tuple(i) for i in init_Poses],
            dtype=[('x', 'f4'), ('y', 'f4'), ('z', 'f4'), ('yaw', 'f4'), ('pitch', 'f4'), ('roll', 'f4')])
        el = PlyElement.describe(vertex, 'vertex')
        PlyData([el], text=True).write(os.path.join(args.output_dir, "init_Poses" + ".ply"))

    init_out_dir = args.output_dir
    mkdir(args.output_dir)

    # connect_to_gopro(parse_arguments()) #Αυτή η εντολή συνδέει τον υπολογιστη με την καμερα μέσω wifi
    # goproCamera = GoProCamera.GoPro()
    # goproCamera.downloadLastMedia(goproCamera.take_photo()) #Οταν ολοκληρωθει αυτη η εντολη , αποθηκευεται η εικονα στο τοπικό φακελο.

    f_base = os.path.join(args.output_dir, "pccl_study_all.csv")
    with open(f_base, 'a', newline='') as csvfile:
        writer = csv.writer(csvfile, delimiter=',')
        writer.writerow(["Dataset",	"Building",	"best_K", "views_T", "Pose ID", "Query ID", "loss", "L2(m)", "angular distance yaw (rad)"])


    for query in all_queries:
        args.query_img = query
        returned_pose = pccl_pano_func.pccl_pano_func(args, logger, room_xyz, room_rgb, room_bbox, init_Poses)
        mqtt_loc.send_json_to_mqtt(returned_pose)
        pass
        #args.init_point_xyz = [returned_pose[0], returned_pose[1], returned_pose[2]]
        #args.skip_histo = True
    
    time_from(tt, "TOTAL", logger)
    ### END OF FILE ###

