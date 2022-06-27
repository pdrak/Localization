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
#import tqdm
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
from goprocam import GoProCamera, constants, exceptions
import time
import ffmpeg
import cv2
import socket
import pccl_pano_func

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

def initial_poses_from_exr(room_bbox, args_inner, logger, device):
    room_exr = cv2.imread(args_inner.room_exr, cv2.IMREAD_ANYDEPTH).clip(0, args_inner.max_valid_depth_m)
    img_h = room_exr.shape[0]
    img_w = room_exr.shape[1]
    sgrid = grid.create_spherical_grid(img_w)

    # First, create translations Ts
    Ts = [np.zeros(3)]
    count_attempts = 0
    count_T = 1
    while True:
        count_attempts += 1
        if count_attempts >= args_inner.init_max_attempts or count_T >= args_inner.init_T:
            if args_inner.debug:
                print("\nCompleted initial T search! Itterations: " + str(count_attempts) + " T: " + str(count_T))
                logger.info("\nCompleted initial T search! Itterations: " + str(count_attempts) + " T: " + str(count_T))
            break
        
        img_u = int(random.uniform(0, img_w))
        img_v = int(random.uniform(0, img_h))
        max_depth_at_img_uv = room_exr[img_v][img_u]
        depth_upper = max(0, max_depth_at_img_uv - args_inner.min_distance_from_end_m)
        depth_lower = min(max_depth_at_img_uv, args_inner.min_distance_between_poses_m)
        if depth_lower > depth_upper: continue
        if args_inner.better_distribution:
            chosen_depth = depth_lower + (depth_upper-depth_lower) * np.sqrt(random.random())
        else:
            chosen_depth = random.uniform(depth_lower, depth_upper)

        uv_to_xyz_at_chosen_depth = cartesian.coords_3d(sgrid, chosen_depth)[0]
        vertex = (
            uv_to_xyz_at_chosen_depth[0][img_v][img_u],
            uv_to_xyz_at_chosen_depth[1][img_v][img_u],
            uv_to_xyz_at_chosen_depth[2][img_v][img_u],
        )
        T = np.asarray(vertex)

        if T[1] > room_bbox['y_max'] - args_inner.min_dist_from_ceiling_m or T[1] < room_bbox['y_min'] + args_inner.min_dist_from_floor_m:
            continue

        discard_pose = False
        for k in Ts:
            if np.linalg.norm(T - k) < args_inner.min_distance_between_poses_m:
                discard_pose = True
                break
        if discard_pose: continue

        Ts.append(T)
        count_T += 1

    # Second, create rotations
    init_P = []
    for k in Ts:
        yaw_offset_deg = random.uniform(0, 360)
        for m in range(args_inner.init_views_per_T):
            yaw = (m * 360.0 / args_inner.init_views_per_T + yaw_offset_deg) % 360
            yaw *= np.pi / 180.0
            pitch = random.uniform(args_inner.min_pitch_deg, args_inner.max_pitch_deg) * (random.getrandbits(1) * 2 - 1)
            pitch *= np.pi / 180.0
            roll = random.uniform(args_inner.min_roll_deg, args_inner.max_roll_deg) * (random.getrandbits(1) * 2 - 1)
            roll *= np.pi / 180.0
            init_P.append([k[0], k[1], k[2], yaw, pitch, roll])
            
    init_P = torch.tensor(init_P, dtype=torch.float32, device=device)
    return init_P


def initial_poses_from_pc(room_bbox, args_inner, logger, device):
    # Create translations Ts
    Ts = [np.zeros(3)]
    count_attempts = 0
    count_T = 1
    while True:
        count_attempts += 1
        if count_attempts >= args_inner.init_max_attempts or count_T >= args_inner.init_T:
            if args_inner.debug:
                print("\nCompleted initial T search! Itterations: " + str(count_attempts) + " T: " + str(count_T))
                logger.info("\nCompleted initial T search! Itterations: " + str(count_attempts) + " T: " + str(count_T))
            break
        
        if room_bbox['x_min'] + args_inner.min_distance_from_end_m > room_bbox['x_max'] - args_inner.min_distance_from_end_m \
            or room_bbox['y_min'] + args_inner.min_dist_from_ceiling_m > room_bbox['y_max'] - args_inner.min_dist_from_floor_m \
            or room_bbox['z_min'] + args_inner.min_distance_from_end_m > room_bbox['z_max'] - args_inner.min_distance_from_end_m:
            break
        
        vertex = (
            random.uniform(room_bbox['x_min'] + args_inner.min_distance_from_end_m, room_bbox['x_max'] - args_inner.min_distance_from_end_m),
            random.uniform(room_bbox['y_min'] + args_inner.min_dist_from_ceiling_m, room_bbox['y_max'] - args_inner.min_dist_from_floor_m),
            random.uniform(room_bbox['z_min'] + args_inner.min_distance_from_end_m, room_bbox['z_max'] - args_inner.min_distance_from_end_m),
        )
        T = np.asarray(vertex)

        discard_pose = False
        for k in Ts:
            if np.linalg.norm(T - k) < args_inner.min_distance_between_poses_m:
                discard_pose = True
                break
        if discard_pose: continue

        Ts.append(T)
        count_T += 1

    # Create rotations
    init_P = []
    for k in Ts:
        yaw_offset_deg = random.uniform(0, 360)
        for m in range(args_inner.init_views_per_T):
            yaw = (m * 360.0 / args_inner.init_views_per_T + yaw_offset_deg) % 360
            yaw *= np.pi / 180.0
            pitch = random.uniform(args_inner.min_pitch_deg, args_inner.max_pitch_deg) * (random.getrandbits(1) * 2 - 1)
            pitch *= np.pi / 180.0
            roll = random.uniform(args_inner.min_roll_deg, args_inner.max_roll_deg) * (random.getrandbits(1) * 2 - 1)
            roll *= np.pi / 180.0
            init_P.append([k[0], k[1], k[2], yaw, pitch, roll])
            
    init_P = torch.tensor(init_P, dtype=torch.float32, device=device)
    return init_P


def initial_poses_around_a_point(room_bbox, args_inner, logger, device):
    # Create translations Ts
    Ts = [np.array(args_inner.init_point_xyz)]
    count_attempts = 0
    count_T = 1
    while True:
        count_attempts += 1
        if count_attempts >= args_inner.init_max_attempts or count_T >= args_inner.init_T:
            if args_inner.debug:
                print("\nCompleted initial T search! Itterations: " + str(count_attempts) + " T: " + str(count_T))
                logger.info("\nCompleted initial T search! Itterations: " + str(count_attempts) + " T: " + str(count_T))
            break
        
        if room_bbox['x_min'] + args_inner.min_distance_from_end_m > room_bbox['x_max'] - args_inner.min_distance_from_end_m \
            or room_bbox['y_min'] + args_inner.min_dist_from_floor_m > room_bbox['y_max'] - args_inner.min_dist_from_ceiling_m \
            or room_bbox['z_min'] + args_inner.min_distance_from_end_m > room_bbox['z_max'] - args_inner.min_distance_from_end_m:
            break
        
        vertex = (
            np.clip(random.uniform(args_inner.init_point_xyz[0] - args_inner.init_point_max_translation_m, args_inner.init_point_xyz[0] + args_inner.init_point_max_translation_m),
                    a_min=room_bbox['x_min'] + args_inner.min_distance_from_end_m, a_max=room_bbox['x_max'] - args_inner.min_distance_from_end_m),
            np.clip(random.uniform(args_inner.init_point_xyz[1] - args_inner.init_point_max_translation_m, args_inner.init_point_xyz[1] + args_inner.init_point_max_translation_m), 
                    a_min=room_bbox['y_min'] + args_inner.min_dist_from_floor_m, a_max=room_bbox['y_max'] - args_inner.min_dist_from_ceiling_m),
            np.clip(random.uniform(args_inner.init_point_xyz[2] - args_inner.init_point_max_translation_m, args_inner.init_point_xyz[2] + args_inner.init_point_max_translation_m),
                    a_min=room_bbox['z_min'] + args_inner.min_distance_from_end_m, a_max=room_bbox['z_max'] - args_inner.min_distance_from_end_m),
        )
        T = np.asarray(vertex)

        discard_pose = False
        for k in Ts:
            if np.linalg.norm(T - k) < args_inner.min_distance_between_poses_m:
                discard_pose = True
                break
        if discard_pose: continue

        Ts.append(T)
        count_T += 1

    # Create rotations
    init_P = []
    for k in Ts:
        yaw_offset_deg = random.uniform(0, 360)
        for m in range(args_inner.init_views_per_T):
            yaw = (m * 360.0 / args_inner.init_views_per_T + yaw_offset_deg) % 360
            yaw *= np.pi / 180.0
            pitch = random.uniform(args_inner.min_pitch_deg, args_inner.max_pitch_deg) * (random.getrandbits(1) * 2 - 1)
            pitch *= np.pi / 180.0
            roll = random.uniform(args_inner.min_roll_deg, args_inner.max_roll_deg) * (random.getrandbits(1) * 2 - 1)
            roll *= np.pi / 180.0
            init_P.append([k[0], k[1], k[2], yaw, pitch, roll])
            
    init_P = torch.tensor(init_P, dtype=torch.float32, device=device)
    return init_P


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
    parser.add_argument("--penalty_factor", default=100000, type=float,
        help="loss penalty factor for bounding-box and rotation constraints. Applies only for --constrained_optimization")
    parser.add_argument("--scheduler", default='cos', help="scheduler type [\'no\' \'rop\' \'step\' \'cos\']")
    parser.add_argument("--rendering_width", default=512, type=int,
        help="rasterization / rendering opperations will be done in this resolution across the pipeline")
    parser.add_argument("--dilate_outs", action="store_true", help="flag to apply pixel dilation to all image outputs.")
    parser.add_argument("--axis", nargs=3, default=[3,1,2], type=int,
        help="list containing the X,Y,Z correspondences with signs (e.g. 3 -1 -2)")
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
        init_Poses = initial_poses_around_a_point(room_bbox, args, logger, device)
    elif args.room_exr:
        init_Poses = initial_poses_from_exr(room_bbox, args, logger, device)
    else:
        init_Poses = initial_poses_from_pc(room_bbox, args, logger, device)
    time_from(t1, "INITIAL POSES", logger, args.debug)

    if args.save_init_poses:
        vertex = np.array([tuple(i) for i in init_Poses],
            dtype=[('x', 'f4'), ('y', 'f4'), ('z', 'f4'), ('yaw', 'f4'), ('pitch', 'f4'), ('roll', 'f4')])
        el = PlyElement.describe(vertex, 'vertex')
        PlyData([el], text=True).write(os.path.join(args.output_dir, "init_Poses" + ".ply"))

    init_out_dir = args.output_dir
    mkdir(args.output_dir)

    for query in all_queries[5:6]:
        args.query_img = query
        returned_pose = pccl_pano_func.pccl_pano(args, device, logger, room_xyz, room_rgb, room_bbox, init_Poses)
        #args.init_point_xyz = [returned_pose[0], returned_pose[1], returned_pose[2]]
        #args.skip_histo = True
    
    time_from(tt, "TOTAL", logger)
    ### END OF FILE ###

