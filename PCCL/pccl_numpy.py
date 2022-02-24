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
import random

import cv2
import grid
import cartesian
from plyfile import PlyData, PlyElement
import math

def main(args):
    # Create initial random poses
    t1 = time.time()
    init_Poses = create_initial_poses()
    time_from(t1, "INITIAL POSES")
    #if args.debug:
    #    vertex = np.array([tuple(i) for i in init_Poses], dtype=[('x', 'f4'), ('y', 'f4'), ('z', 'f4'), ('yaw', 'f4'), ('pitch', 'f4'), ('roll', 'f4')])
    #    el = PlyElement.describe(vertex, 'vertex')
    #    PlyData([el], text=True).write(os.path.join(args.output_dir, "init_Poses.ply"))

    # Calculate Extrinsics for all initial poses
    t2 = time.time()
    Extrinsics = []
    for k in init_Poses:
        Extrinsics.append(calculate_Extrinsics(k))
    time_from(t2, "EXTRINSICS")

    # Parse the query image and calculate sensor_plane_z and sensor limits
    query_img = cv2.cvtColor(cv2.imread(args.query_img, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
    query_img_width = query_img.shape[1]
    query_img_height = query_img.shape[0]
    sensor_plane_z = 1 / np.tan(args.fov * 0.5 * np.pi / 180.0)
    sensor_x_max = 1.0
    sensor_x_min = -sensor_x_max
    sensor_y_max = query_img_height / query_img_width
    sensor_y_min = -sensor_y_max

    # Calculate Intrinsics 
    Intr = np.zeros((3,4))
    Intr[0][0] = sensor_plane_z
    Intr[1][1] = sensor_plane_z
    Intr[2][2] = 1

    # Project pointcloud to all poses
    t3 = time.time()
    room_ply = PlyData.read(args.room_ply)["vertex"]
    room_xyz = np.stack((room_ply['x'],room_ply['y'],room_ply['z'],np.ones((room_ply.count,),dtype=float)), axis=1).T
    room_rgb = np.stack((room_ply['red'],room_ply['green'],room_ply['blue']), axis=1)
    init_Projected = []
    for Ext in Extrinsics:
        filtered_proj = filtered_projection(Ext , room_xyz , Intr , room_rgb , sensor_x_max , sensor_x_min , sensor_y_max , sensor_y_min)
        if len(filtered_proj) == 0:
            continue
        init_Projected.append(filtered_proj)
        #if args.debug:
        #    show_proj_img(query_img_height//4, query_img_width//4, filtered_proj)
    time_from(t3, "PROJECTIONS")

    # Calculate Histogram-loss for all initial poses
    t4 = time.time()
    red_hist_query = np.histogram(query_img[:,:,0], bins=256//args.histo_bin_size, range=(0,255), density=True)[0]
    green_hist_query = np.histogram(query_img[:,:,1], bins=256//args.histo_bin_size, range=(0,255), density=True)[0]
    blue_hist_query = np.histogram(query_img[:,:,2], bins=256//args.histo_bin_size, range=(0,255), density=True)[0]
    hist_loss = []
    for k in init_Projected:
        k_arr = np.array(k)
        red_proj = k_arr[:,2]
        green_proj = k_arr[:,3]
        blue_proj = k_arr[:,4]
        red_hist_proj = np.histogram(red_proj, bins=256//args.histo_bin_size, range=(0,255), density=True)[0]
        green_hist_proj = np.histogram(green_proj, bins=256//args.histo_bin_size, range=(0,255), density=True)[0]
        blue_hist_proj = np.histogram(blue_proj, bins=256//args.histo_bin_size, range=(0,255), density=True)[0]
    
        red_hist_loss = abs(red_hist_query - red_hist_proj).sum()
        green_hist_loss = abs(green_hist_query - green_hist_proj).sum()
        blue_hist_loss = abs(blue_hist_query - blue_hist_proj).sum()
        hist_loss.append(red_hist_loss + green_hist_loss + blue_hist_loss)
    time_from(t4, "HISTOGRAMS")
    
    # Sort initial_poses by histogram-loss and pick the k-best  
    sorted_init_Projected = [x for _, x in sorted(zip(hist_loss, init_Projected))][0:args.best_K]
    #if args.debug:
    #    sorted_indices = range(len(init_Projected))
    #    sorted_indices = [x for _, x in sorted(zip(hist_loss, sorted_indices))][0:args.best_K]
    #    sorted_hist_loss = sorted(hist_loss)
    #    for i, k, m in zip(sorted_indices, sorted_init_Projected, sorted_hist_loss):
    #        print("id: " + str(i) + "  loss: " + str(m), end = '\t')
    #        if args.query_img_poses:
    #            query_pose_index = int(args.query_img.split("\\")[-1].split("_")[0])
    #            with open(args.query_img_poses, "r") as poses_csv:
    #                lines = poses_csv.readlines()
    #                line = lines[query_pose_index + 1].split(",")
    #                query_pose = [float(line[1]), float(line[2]), float(line[3]), float(line[4][:-1]), 0, 0]
    #                print(calculate_metrics(init_Poses[i], query_pose))
    #        show_proj_img(query_img_height//4, query_img_width//4, k)
    #        print()

    # Optimization
    print(loss(sorted_init_Projected[0], query_img), "  ", len(sorted_init_Projected[0]))
    print(loss(sorted_init_Projected[1], query_img), "  ", len(sorted_init_Projected[1]))
    print(loss(sorted_init_Projected[2], query_img), "  ", len(sorted_init_Projected[2]))
    print(loss(sorted_init_Projected[3], query_img), "  ", len(sorted_init_Projected[3]))
    print(loss(sorted_init_Projected[4], query_img), "  ", len(sorted_init_Projected[4]))
    # GOING TO TORCH... :D
    
    pass # end of main

def create_initial_poses():
    room_exr = cv2.imread(args.room_exr, cv2.IMREAD_ANYDEPTH).clip(0, args.max_valid_depth)
    img_h = room_exr.shape[0]
    img_w = room_exr.shape[1]
    sgrid = grid.create_spherical_grid(img_w)

    # First, create translations Ts
    Ts = [np.zeros(3)]
    count_attempts = 0
    count_T = 1
    while True:
        count_attempts += 1
        if count_attempts >= args.init_max_attempts or count_T >= args.init_T:
            print("\nCompleted initial T search! Itterations: " + str(count_attempts) + " T: " + str(count_T))
            logger.info("\nCompleted initial T search! Itterations: " + str(count_attempts) + " T: " + str(count_T))
            break
        
        img_u = int(random.uniform(0, img_w))
        img_v = int(random.uniform(0, img_h))
        if args.y_trans_max_m == 0:
            img_v = img_h//2
        max_depth_at_img_uv = room_exr[img_v][img_u]
        depth_upper = max(0, max_depth_at_img_uv - args.min_distance_from_ray_end_m)
        depth_lower = min(max_depth_at_img_uv, args.min_distance_between_poses_m)
        if depth_lower > depth_upper:
            continue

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

        if abs(T[1]) < args.y_trans_min_m or abs(T[1]) > args.y_trans_max_m:
            continue

        discard_pose = False
        for k in Ts:
            if np.linalg.norm(T - k) < args.min_distance_between_poses_m:
                discard_pose = True
                break
        if discard_pose:
            continue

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
    return init_P

def calculate_Extrinsics(k):
    x_trans = k[0]
    y_trans = k[1]
    z_trans = k[2]
    yaw_rad = k[3]
    pitch_rad = k[4]
    roll_rad = k[5]
    Ext = np.zeros((4,4))
    # https://en.wikipedia.org/wiki/Rotation_matrix (α=roll_rad|z, β=yaw_rad|y, γ=pitch_rad|x) and just use the Inverse of it
    # -yaw + pi to be the same as our renders in blender
    yaw_rad = -yaw_rad + np.pi
    Ext[0][0] = np.cos(roll_rad) * np.cos(yaw_rad)
    Ext[0][1] = np.cos(roll_rad) * np.sin(yaw_rad) * np.sin(pitch_rad) - np.sin(roll_rad) * np.cos(pitch_rad)
    Ext[0][2] = np.cos(roll_rad) * np.sin(yaw_rad) * np.cos(pitch_rad) + np.sin(roll_rad) * np.sin(pitch_rad)
    Ext[0][3] = x_trans
    Ext[1][0] = np.sin(roll_rad) * np.cos(yaw_rad)
    Ext[1][1] = np.sin(roll_rad) * np.sin(yaw_rad) * np.sin(pitch_rad) + np.cos(roll_rad) * np.cos(pitch_rad)
    Ext[1][2] = np.sin(roll_rad) * np.sin(yaw_rad) * np.cos(pitch_rad) - np.cos(roll_rad) * np.sin(pitch_rad)
    Ext[1][3] = y_trans
    Ext[2][0] = -np.sin(yaw_rad)
    Ext[2][1] = np.cos(yaw_rad) * np.sin(pitch_rad)
    Ext[2][2] = np.cos(yaw_rad) * np.cos(pitch_rad)
    Ext[2][3] = z_trans
    Ext[3][3] = 1
    Ext = np.linalg.inv(Ext)
    return Ext

# Does the projection of the pointcloud on the film and discards everything that falls out of it.
def filtered_projection(Ext, room_xyz, Intr, room_rgb, sensor_x_max, sensor_x_min, sensor_y_max, sensor_y_min):
    Xformed_pc = Ext @ room_xyz
    all_proj = ((Intr @ Xformed_pc) / abs(Xformed_pc[2])).T
    filtered_proj = []
    for i in range(len(all_proj)):
        if all_proj[i][2] > 0 \
        and all_proj[i][0] <= sensor_x_max and all_proj[i][0] >= sensor_x_min \
        and all_proj[i][1] <= sensor_y_max and all_proj[i][1] >= sensor_y_min:
            filtered_proj.append([all_proj[i][0], all_proj[i][1], room_rgb[i][0], room_rgb[i][1], room_rgb[i][2]])
    return filtered_proj

def loss(pointcloud, query_img):
    loss = 0.0
    img_w_half = query_img.shape[1]//2
    img_h_half = query_img.shape[0]//2
    for k in pointcloud:
        x_pixel = (k[0] * img_w_half + img_w_half).astype(int)
        y_pixel = (k[1] * img_w_half + img_h_half).astype(int)
        # ta pixel values einai uint8. prepei oi prakseis pou epontai na ginoun se int32, oste na support arnitika kai squares
        pc_color = np.array(k[2:], dtype='int32')
        query_color = np.array(query_img[y_pixel, x_pixel], dtype='int32')
        loss += abs(pc_color - query_color) # L1
        #loss += (pc_color - query_color)**2 # L1 MSE
        #loss += np.linalg.norm(pc_color - query_color) # L2
    loss = (loss / len(pointcloud)).sum()
    return loss

# TODO: rectify metric 
def calculate_metrics(init_pose, query_pose):
    tran_error = np.linalg.norm(np.array(init_pose[0:3]) - np.array(query_pose[0:3]))
    a = np.array(init_pose[3:])
    b = np.array(query_pose[3:])
    rot_error = abs(a-b)
    count = 0
    for k in rot_error:
        if k > np.pi:
            k = 2*np.pi - k
            rot_error[count] = k
        count += 1
    rot_error = rot_error.sum()*360/np.pi
    return [tran_error, rot_error]

def show_proj_img(img_h, img_w, filtered_proj):
    img_w_half = img_w//2
    img_h_half = img_h//2
    img = np.zeros((img_h, img_w, 3), dtype='uint8')
    for k in filtered_proj:
        x_pixel = (k[0] * img_w_half + img_w_half).astype(int)
        y_pixel = (k[1] * img_w_half + img_h_half).astype(int)
        img[y_pixel][x_pixel][0] = k[2]
        img[y_pixel][x_pixel][1] = k[3]
        img[y_pixel][x_pixel][2] = k[4]
    cv2.imshow("initial poses", mat=cv2.cvtColor(img,cv2.COLOR_RGB2BGR))
    cv2.waitKey(0)

def time_from(start_time, description):
    end_time = time.time() - start_time
    delta_str = str(datetime.timedelta(seconds=int(end_time)))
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

if __name__ == "__main__":
    script_name = os.path.basename(__file__)
    parser = ArgumentParser(description = script_name)
    parser.add_argument("--config", is_config_file=True, help="config file")
    parser.add_argument("--debug", action="store_true", help="save various intermediate files")
    parser.add_argument("--output_dir", required=True, help="path where to save output files")
    parser.add_argument("--seed", default=161053, type=int, help="rng seed")
    
    parser.add_argument("--room_ply", required=True, help="path of input room colored pointcloud")
    parser.add_argument("--room_exr", required=True, help="path of input room depth .exr")
    parser.add_argument("--query_img", required=True, help="path of query perspective rgb image")
    parser.add_argument("--query_img_poses", help="path to .csv file containing the poses of the query images")
    parser.add_argument("--fov", required=True, type=float, help="query image's field of view (deg)")
    parser.add_argument("--max_valid_depth", default=50.0, type=float, help="max valid value of input depth image (m)")
    parser.add_argument("--min_distance_from_ray_end_m", default=1.0, type=float, help="")
    parser.add_argument("--min_distance_between_poses_m", default=1.0, type=float, help="")
    parser.add_argument("--y_trans_min_m", default=0.0, type=float, help="translation on the vertical (up) axis")
    parser.add_argument("--y_trans_max_m", default=1.0, type=float, help="translation on the vertical (up) axis")
    parser.add_argument("--min_pitch_deg", default=0, type=float, help="look up-down")
    parser.add_argument("--max_pitch_deg", default=45.0, type=float, help="look up-down")
    parser.add_argument("--min_roll_deg", default=0, type=float, help="lean left-right")
    parser.add_argument("--max_roll_deg", default=45.0, type=float, help="lean left-right")
    parser.add_argument("--init_T", default=50, type=int, help="initial number of translations to test")
    parser.add_argument("--better_distribution", action="store_true",
        help="flag to sample from a distribution that mitigates the effect of outwards diminishing points density.")
    parser.add_argument("--init_max_attempts", default=1000, type=int, help="max attempts to find init_T-feasible translations")
    parser.add_argument("--init_views_per_T", default=4, type=int,
        help="how many views to take around the yaw-axis of each translation \n(one view every 360/init_views_per_T degrees)")
    parser.add_argument("--histo_bin_size", default=1, type=int, help="histogram's bin size")
    parser.add_argument("--best_K", default=20, type=int, help="first stage's best(histogram) number of poses to keep")
    parser.add_argument("--gd_itters", default=100, type=int, help="gradient-descend max itterations per pose")

    args = parser.parse_args()
    if args.output_dir: mkdir(args.output_dir)
    random.seed(args.seed)

    logger = setup_logger(name = "logger", save_dir = args.output_dir, filename = script_name + ".log")
    print("\nSTART!\nArguments:{}".format(pprint.pformat(args.__dict__)))
    logger.info("\nSTART!\nArguments:{}".format(pprint.pformat(args.__dict__)))
    
    t0 = time.time()
    main(args)
    time_from(t0, "TOTAL")