import csv
from configargparse import ArgumentParser
import os
import cv2
import numpy as np
import random
from plyfile import PlyData, PlyElement
import logging
import pprint
import grid
import cartesian
import glob
import tqdm
import torch

def main(args):
    f_base = os.path.join(args.output_dir, "random_poses")
    with open(f_base + ".csv", 'w', newline='') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(["scanid","x","y","z","yaw"])
    
        if not args.glob_room_exr :
            all_ply = glob.glob(args.glob_room_ply)
            pbar = tqdm.trange(len(all_ply))
            for i in pbar:
                room_ply_path = all_ply[i]
                pbar.set_description("Processing " + room_ply_path)
                pbar.refresh()
                
                room_ply = PlyData.read(room_ply_path)["vertex"]
                room_xyz = np.stack((room_ply['x'],room_ply['y'],room_ply['z'],np.ones((room_ply.count,),dtype=float)), axis=1).T
                room_rgb = np.stack((room_ply['red'],room_ply['green'],room_ply['blue']), axis=1)

                room_bbox = {
                    "x_min": room_xyz[0].min(),
                    "x_max": room_xyz[0].max(),
                    "y_min": room_xyz[1].min(),
                    "y_max": room_xyz[1].max(),
                    "z_min": room_xyz[2].min(),
                    "z_max": room_xyz[2].max()
                }

                # Create Translations
                Ts = [np.zeros(3)]
                count_attempts = 0
                count_T = 1
                while True:
                    count_attempts += 1
                    if count_attempts >= args.init_max_attempts or count_T >= args.init_T:
                        if args.debug:
                            print("\nCompleted initial T search! Itterations: " + str(count_attempts) + " T: " + str(count_T))
                            logger.info("\nCompleted initial T search! Itterations: " + str(count_attempts) + " T: " + str(count_T))
                        break
                    
                    vertex = (
                        random.uniform(room_bbox['x_min'] + args.min_distance_from_end_m, room_bbox['x_max'] - args.min_distance_from_end_m),
                        random.uniform(room_bbox['y_min'] + args.min_dist_from_floor_m, room_bbox['y_max'] - args.min_dist_from_ceiling_m),
                        random.uniform(room_bbox['z_min'] + args.min_distance_from_end_m, room_bbox['z_max'] - args.min_distance_from_end_m),
                    )
                    T = np.asarray(vertex)

                    discard_pose = False
                    for k in Ts:
                        if np.linalg.norm(T - k) < args.min_distance_between_poses_m:
                            discard_pose = True
                            break
                    if discard_pose: continue

                    Ts.append(T)
                    count_T += 1

                # Create rotations
                init_P = []
                for k in Ts:
                    yaw_offset_deg = random.uniform(0, 360)
                    for m in range(args.init_views_per_T):
                        yaw = (m * 360.0 / args.init_views_per_T + yaw_offset_deg) % 360
                        yaw *= np.pi / 180.0
                        pitch = random.uniform(args.min_pitch_deg, args.max_pitch_deg) * (random.getrandbits(1) * 2 - 1)
                        pitch *= np.pi / 180.0
                        roll = random.uniform(args.min_roll_deg, args.max_roll_deg) * (random.getrandbits(1) * 2 - 1)
                        roll *= np.pi / 180.0
                        init_P.append([k[0], k[1], k[2], yaw, pitch, roll])
                        writer.writerow([room_ply_path, str(k[0]) , str(k[1]) , str(k[2]) , str(yaw)])
                        
        else:
            all_exr = glob.glob(args.glob_room_exr)
            pbar = tqdm.trange(len(all_exr))
            for i in pbar:
                room_exr_path = all_exr[i]
                pbar.set_description("Processing " + room_exr_path)
                pbar.refresh()
                room_exr = cv2.imread(room_exr_path, cv2.IMREAD_ANYDEPTH).clip(0, args.max_valid_depth_m)
                img_h = room_exr.shape[0]
                img_w = room_exr.shape[1]
                sgrid = grid.create_spherical_grid(img_w)
            
                # recreate 3d by exr
                room_xyz = cartesian.coords_3d(sgrid, torch.from_numpy(room_exr).clip(0, args.max_valid_depth_m))
                room_bbox = {
                    "x_min": room_xyz[0,0,:,:].min(),
                    "x_max": room_xyz[0,0,:,:].max(),
                    "y_min": room_xyz[0,1,:,:].min(),
                    "y_max": room_xyz[0,1,:,:].max(),
                    "z_min": room_xyz[0,2,:,:].min(),
                    "z_max": room_xyz[0,2,:,:].max()
                }
            
                # First, create translations Ts
                Ts = [np.zeros(3)]
                count_attempts = 0
                count_T = 1
                while True:
                    count_attempts += 1
                    if count_attempts >= args.init_max_attempts or count_T >= args.init_T:
                        if args.debug:
                            print("\nCompleted initial T search! Itterations: " + str(count_attempts) + " T: " + str(count_T))
                            logger.info("\nCompleted initial T search! Itterations: " + str(count_attempts) + " T: " + str(count_T))
                        break
                    
                    img_u = int(random.uniform(0, img_w))
                    img_v = int(random.uniform(0, img_h))
                    max_depth_at_img_uv = room_exr[img_v][img_u]
                    depth_upper = max(0, max_depth_at_img_uv - args.min_distance_from_end_m)
                    depth_lower = min(max_depth_at_img_uv, args.min_distance_between_poses_m)
                    if depth_lower > depth_upper: continue
                    if args.better_distribution:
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
            
                    if T[1] > room_bbox['y_max'] - args.min_dist_from_ceiling_m or T[1] < room_bbox['y_min'] + args.min_dist_from_floor_m: continue
            
                    discard_pose = False
                    for k in Ts:
                        if np.linalg.norm(T - k) < args.min_distance_between_poses_m:
                            discard_pose = True
                            break
                    if discard_pose: continue
            
                    Ts.append(T)
                    count_T += 1
            
                # Second, create rotations
                init_P = []
                for k in Ts:
                    yaw_offset_deg = random.uniform(0, 360)
                    for m in range(args.init_views_per_T):
                        yaw = (m * 360.0 / args.init_views_per_T + yaw_offset_deg) % 360
                        yaw *= np.pi / 180.0
                        pitch = random.uniform(args.min_pitch_deg, args.max_pitch_deg) * (random.getrandbits(1) * 2 - 1)
                        pitch *= np.pi / 180.0
                        roll = random.uniform(args.min_roll_deg, args.max_roll_deg) * (random.getrandbits(1) * 2 - 1)
                        roll *= np.pi / 180.0
                        init_P.append([k[0], k[1], k[2], yaw, pitch, roll])
                        writer.writerow([room_exr_path, str(k[0]) , str(k[1]) , str(k[2]) , str(yaw)])
                        
        writer.writerow(" ")
    if(args.export_ply):
        vertex = np.array([tuple(i) for i in init_P],
            dtype=[('x', 'f4'), ('y', 'f4'), ('z', 'f4'), ('yaw', 'f4'), ('pitch', 'f4'), ('roll', 'f4')])
        el = PlyElement.describe(vertex, 'vertex')
        PlyData([el], text=True).write(os.path.join(args.output_dir, "init_P.ply"))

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
    script_name = os.path.basename(__file__)
    parser = ArgumentParser(description = script_name)
    parser.add_argument("--output_dir", required=True, help="path where to save output files")
    parser.add_argument("--seed", default=161053, type=int, help="rng seed")
    parser.add_argument("--glob_room_ply", help="path of input room colored pointcloud")
    parser.add_argument("--glob_room_exr",
        help="path of input room's depth .exr. If it exists, it calculates the initial poses by sampling pixels on this image \
        instead of picking random locations inside the room pointcloud's bounding-box")
    parser.add_argument("--init_max_attempts", default=400, type=int, help="max attempts to find init_T-feasible translations")
    parser.add_argument("--init_T", default=20, type=int, help="initial number of translations to test")
    parser.add_argument("--init_views_per_T", default=8, type=int,
        help="how many views to take around the yaw-axis of each translation \n(one view every 360/init_views_per_T degrees)")
    parser.add_argument("--max_valid_depth_m", default=10.0, type=float,
        help="max valid value of input depth image (in meters, valid only for creating initial poses with --room_exr)")
    parser.add_argument("--min_distance_from_end_m", default=1.0, type=float, help="min distance from ray's end or bounding-box \
        (for the bounding-box case, it means along the X (left-right) and Z (forward-backwards) axes)")
    parser.add_argument("--min_distance_between_poses_m", default=1.0, type=float, help="")
    parser.add_argument("--min_dist_from_floor_m", default=1.0, type=float, help="minimum distance from floor")
    parser.add_argument("--min_dist_from_ceiling_m", default=1.0, type=float, help="minimum distance from ceiling")
    parser.add_argument("--min_pitch_deg", default=0, type=float, help="look up-down")
    parser.add_argument("--max_pitch_deg", default=10.0, type=float, help="look up-down")
    parser.add_argument("--min_roll_deg", default=0, type=float, help="lean left-right")
    parser.add_argument("--max_roll_deg", default=10.0, type=float, help="lean left-right")
    parser.add_argument("--debug", action="store_true", help="save various intermediate files")
    parser.add_argument("--export_ply", action="store_true", help="Flag for exporting random poses as ply")
    parser.add_argument("--better_distribution", action="store_true",
        help="flag to sample from a distribution that mitigates the effect of outwards diminishing points density. \
        (valid only for creating initial poses with --room_exr)")
    args = parser.parse_args()

    logger = setup_logger(name = "logger", save_dir = args.output_dir, filename = script_name + ".log")
    random.seed(args.seed)
    print("\nSTART!\n\nArguments:{}".format(pprint.pformat(args.__dict__)))
    logger.info("\nSTART!\n\nArguments:{}".format(pprint.pformat(args.__dict__)))

    main(args)