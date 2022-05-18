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
import torch
import csv
import torchvision.transforms.functional as fn
from PIL import Image

def main(args):
    # Open room .ply and query image
    t0 = time.time()
    room_ply = PlyData.read(args.room_ply)["vertex"]
    query_img = cv2.cvtColor(cv2.imread(args.query_img, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
    time_from(t0, "OPEN PLY AND QUERY IMAGE", args.debug)
    
    room_xyz = np.stack((room_ply['x'],room_ply['y'],room_ply['z'],np.ones((room_ply.count,),dtype=float)), axis=1).T
    room_rgb = np.stack((room_ply['red'],room_ply['green'],room_ply['blue']), axis=1)
    aspect_ratio = query_img.shape[1] / query_img.shape[0]
    width = args.rendering_width
    height = int(args.rendering_width/aspect_ratio)
    aspect_ratio = width / height
    query_img = cv2.resize(query_img, (width, height), interpolation=cv2.INTER_LANCZOS4)
    query_img = torch.tensor(query_img, dtype=torch.uint8, device=device)
    # Calculate room's bounding-box
    room_bbox = {
        "x_min": room_xyz[0].min(),
        "x_max": room_xyz[0].max(),
        "y_min": room_xyz[1].min(),
        "y_max": room_xyz[1].max(),
        "z_min": room_xyz[2].min(),
        "z_max": room_xyz[2].max()
    }
    
    # Create initial random poses
    t1 = time.time()
    if args.init_point_xyz:
        init_Poses = initial_poses_around_a_point(room_bbox, args.init_point_xyz, args.init_point_max_translation_m)
    elif args.room_exr:
        init_Poses = initial_poses_from_exr(room_bbox)
    else:
        init_Poses = initial_poses_from_pc(room_bbox)
    time_from(t1, "INITIAL POSES", args.debug)

    if args.save_init_poses:
        vertex = np.array([tuple(i) for i in init_Poses],
            dtype=[('x', 'f4'), ('y', 'f4'), ('z', 'f4'), ('yaw', 'f4'), ('pitch', 'f4'), ('roll', 'f4')])
        el = PlyElement.describe(vertex, 'vertex')
        PlyData([el], text=True).write(os.path.join(args.output_dir, "init_Poses.ply"))

    room_xyz = torch.tensor(room_xyz, dtype=torch.float32, device=device)
    room_rgb = torch.tensor(room_rgb, dtype=torch.uint8, device=device)

    if not args.skip_histo:
        # Calculate Extrinsics for all initial poses
        init_Extrinsics = []
        for k in init_Poses:
            init_Extrinsics.append(calculate_Extrinsics(k))

        # Project pointcloud to all poses
        t3 = time.time()
        init_Projected = []
        for Ext in init_Extrinsics:
            projected = projection(Ext, width, height, aspect_ratio, room_xyz, room_rgb, args.axis, args.depth_test, args.stride)
            init_Projected.append(projected)
            if args.show_projections: show_rasterized(projected, "--show_projections", args.dilated_prints)    
        time_from(t3, "PROJECTIONS", args.debug)

        # Calculate Histogram loss for all initial poses
        t4 = time.time()
        hist_loss = histogram_loss_all(query_img, init_Projected, args.full_histo)
        time_from(t4, "HISTOGRAMS", args.debug)

        # Sort initial_poses by histogram loss and pick the k-best  
        init_Projected = [x for _,x in sorted(zip(hist_loss, init_Projected), key=lambda y: y[0])][0:args.best_K]
        init_Poses = [x for _,x in sorted(zip(hist_loss, init_Poses), key=lambda y: y[0])][0:args.best_K]
        
        if args.show_best_histo:
            sorted_indices = [x for _,x in sorted(zip(hist_loss, range(len(hist_loss))), key=lambda y: y[0])][0:args.best_K]
            sorted_hist_loss = sorted(hist_loss)
            for i, k, m, n in zip(sorted_indices, init_Projected, sorted_hist_loss, init_Poses):
                if args.query_img_poses:
                    metric = calculate_metrics(n)
                    print(f"id: {i}     histogramm loss: {m}     Metric L2 (m): {metric[0].item()} Angular Distance (rad): {metric[1].item()}")
                    logger.info(f"id: {i}     histogramm loss: {m}     Metric L2 (m): {metric[0].item()} Angular Distance (rad): {metric[1].item()}")
                else:
                    print(f"id: {i}     histogramm loss: {m}")
                    logger.info(f"id: {i}     histogramm loss: {m}")
                show_rasterized(k, "--show_best_histo", args.dilated_prints)

    # Optimization
    best_loss = torch.tensor(float('inf'), device=device)
    best_pose = None
    best_projected = None
    for i in range(len(init_Poses)):
        t5 = time.time()
        pose = init_Poses[i]
        pose.requires_grad_()
        opt = torch.optim.Adam([pose], lr=args.lr)
        
        if args.scheduler == 'no':
            pass # no lr scheduler
        elif args.scheduler == 'rop':
            sch = torch.optim.lr_scheduler.ReduceLROnPlateau(opt, factor=0.25)
        elif args.scheduler == 'step':
            sch = torch.optim.lr_scheduler.StepLR(opt, step_size=args.itters//2, gamma=0.25)
        elif args.scheduler == 'cos':
            sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=args.itters)
        else:
            raise ValueError(f"scheduler type [\'no\' \'rop\' \'step\' \'cos\']. Got = {args.scheduler}")
        
        for j in range(args.itters):
            opt.zero_grad()
            Ext = calculate_Extrinsics(pose)
            projected = projection(Ext, width, height, aspect_ratio, room_xyz, room_rgb, args.axis, args.depth_test, args.stride)
            if projected[:,:,1].count_nonzero() < args.min_vertex_count:
                loss = torch.tensor(float('inf'), device=device)
                break # abandon pose if its optimization got you to a sparse view
            if args.constrained_optimization:
                loss = sampling_loss_constrained(pose, room_bbox, projected, query_img, args.sampl_loss, args.penalty_factor)
            else:
                loss = sampling_loss(projected, query_img, args.sampl_loss)
            loss.backward()
            opt.step()
            if args.scheduler != 'no':
                sch.step(metrics=loss) if args.scheduler == 'rop' else sch.step()

            if args.show_optimization:
                if j % 10 != 0: continue
                print(f"\nPose: {i}     Itteration: {j}     Loss: {loss.item()}     Pose: {pose.cpu().detach().numpy()}")
                logger.info(f"\nPose: {i}     Itteration: {j}     Loss: {loss.item()}     Pose: {pose.cpu().detach().numpy()}")
                if args.query_img_poses:
                    metric = calculate_metrics(pose)
                    print(f"Metric L2 (m): {metric[0].item()} Angular Distance (rad): {metric[1].item()}")
                    logger.info(f"Metric L2 (m): {metric[0].item()} Angular Distance (rad): {metric[1].item()}")
                show_rasterized(projected, "--show_optimization", args.dilated_prints, wait=2)
        
        if loss < best_loss:
            best_loss = loss
            best_pose = pose
            best_projected = projected
        time_from(t5, f"POSE OPT {i}", args.debug)
    
    # If found no valid poses, terminate
    f_base = os.path.join(args.output_dir, "best")
    if torch.isinf(best_loss):
        print("\nFound no valid poses!")
        logger.info("\nFound no valid poses!")
        with open(f_base + ".csv", 'w', newline='') as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow([str(float('nan'))]) # nan is code for found no valid poses
        return
    
    # Print best
    print(f"\nBest pose: {best_pose.cpu().detach().numpy()}     Loss: {best_loss.item()}")
    logger.info(f"\nBest pose: {best_pose.cpu().detach().numpy()}     Loss: {best_loss.item()}")
    if args.query_img_poses:
        best_metric = calculate_metrics(best_pose)
        print(f"Metric L2 (m): {best_metric[0].item()} Angular Distance (rad): {best_metric[1].item()}")
        logger.info(f"Metric L2 (m): {best_metric[0].item()} Angular Distance (rad): {best_metric[1].item()}")
    
    t6 = time.time()
    # Save best pose as image
    save_rasterized(best_projected, os.path.join(args.output_dir, f_base + ".png"), args.dilated_prints)
    # Save best pose as csv
    with open(f_base + ".csv", 'w', newline='') as csvfile:
        writer = csv.writer(csvfile)
        best_pose_np = best_pose.cpu().detach().numpy()
        writer.writerow([str(best_pose_np[0])])
        writer.writerow([str(best_pose_np[1])])
        writer.writerow([str(best_pose_np[2])])
        writer.writerow([str(best_pose_np[3])])
        writer.writerow([str(best_pose_np[4])])
        writer.writerow([str(best_pose_np[5])])
        writer.writerow([str(best_loss.item())])
        if args.query_img_poses:
            writer.writerow([str(best_metric.item())])
    time_from(t6, f"FILE SAVES", args.debug)
    

def initial_poses_from_exr(room_bbox):
    room_exr = cv2.imread(args.room_exr, cv2.IMREAD_ANYDEPTH).clip(0, args.max_valid_depth_m)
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

        if T[1] > room_bbox['y_max'] - args.min_dist_from_ceiling_m or T[1] < room_bbox['y_min'] + args.min_dist_from_floor_m:
            continue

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
            
    init_P = torch.tensor(init_P, dtype=torch.float32, device=device)
    return init_P


def initial_poses_from_pc(room_bbox):
    # Create translations Ts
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
        
        if room_bbox['x_min'] + args.min_distance_from_end_m > room_bbox['x_max'] - args.min_distance_from_end_m \
            or room_bbox['y_min'] + args.min_dist_from_floor_m > room_bbox['y_max'] - args.min_dist_from_ceiling_m \
            or room_bbox['z_min'] + args.min_distance_from_end_m > room_bbox['z_max'] - args.min_distance_from_end_m:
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
            
    init_P = torch.tensor(init_P, dtype=torch.float32, device=device)
    return init_P


def initial_poses_around_a_point(room_bbox, init_point_xyz, init_point_max_translation_m):
    # Create translations Ts
    Ts = [np.array(init_point_xyz)]
    count_attempts = 0
    count_T = 1
    while True:
        count_attempts += 1
        if count_attempts >= args.init_max_attempts or count_T >= args.init_T:
            if args.debug:
                print("\nCompleted initial T search! Itterations: " + str(count_attempts) + " T: " + str(count_T))
                logger.info("\nCompleted initial T search! Itterations: " + str(count_attempts) + " T: " + str(count_T))
            break
        
        if room_bbox['x_min'] + args.min_distance_from_end_m > room_bbox['x_max'] - args.min_distance_from_end_m \
            or room_bbox['y_min'] + args.min_dist_from_floor_m > room_bbox['y_max'] - args.min_dist_from_ceiling_m \
            or room_bbox['z_min'] + args.min_distance_from_end_m > room_bbox['z_max'] - args.min_distance_from_end_m:
            break
        
        vertex = (
            np.clip(random.uniform(init_point_xyz[0] - init_point_max_translation_m, init_point_xyz[0] + init_point_max_translation_m),
                    a_min=room_bbox['x_min'] + args.min_distance_from_end_m, a_max=room_bbox['x_max'] - args.min_distance_from_end_m),
            np.clip(random.uniform(init_point_xyz[1] - init_point_max_translation_m, init_point_xyz[1] + init_point_max_translation_m), 
                    a_min=room_bbox['y_min'] + args.min_dist_from_floor_m, a_max=room_bbox['y_max'] - args.min_dist_from_ceiling_m),
            np.clip(random.uniform(init_point_xyz[2] - init_point_max_translation_m, init_point_xyz[2] + init_point_max_translation_m),
                    a_min=room_bbox['z_min'] + args.min_distance_from_end_m, a_max=room_bbox['z_max'] - args.min_distance_from_end_m),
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
            
    init_P = torch.tensor(init_P, dtype=torch.float32, device=device)
    return init_P


def calculate_Extrinsics(k):
    # https://en.wikipedia.org/wiki/Rotation_matrix (α=roll_rad|z, β=yaw_rad|y, γ=pitch_rad|x) and just use the Inverse of it
    x_trans = k[0]
    y_trans = k[1]
    z_trans = k[2]
    yaw_rad = k[3]
    # -yaw + pi to be the same as our renders in blender
    yaw_rad = -yaw_rad + np.pi
    pitch_rad = k[4]
    roll_rad = k[5]
    
    ext_00 = (torch.cos(roll_rad) * torch.cos(yaw_rad)).unsqueeze(0)
    ext_01 = (torch.cos(roll_rad) * torch.sin(yaw_rad) * torch.sin(pitch_rad) - torch.sin(roll_rad) * torch.cos(pitch_rad)).unsqueeze(0)
    ext_02 = (torch.cos(roll_rad) * torch.sin(yaw_rad) * torch.cos(pitch_rad) + torch.sin(roll_rad) * torch.sin(pitch_rad)).unsqueeze(0)
    ext_03 = x_trans.unsqueeze(0)
    ext_0 = torch.cat((ext_00, ext_01, ext_02, ext_03), dim=0)

    ext_10 = (torch.sin(roll_rad) * torch.cos(yaw_rad)).unsqueeze(0)
    ext_11 = (torch.sin(roll_rad) * torch.sin(yaw_rad) * torch.sin(pitch_rad) + torch.cos(roll_rad) * torch.cos(pitch_rad)).unsqueeze(0)
    ext_12 = (torch.sin(roll_rad) * torch.sin(yaw_rad) * torch.cos(pitch_rad) - torch.cos(roll_rad) * torch.sin(pitch_rad)).unsqueeze(0)
    ext_13 = y_trans.unsqueeze(0)
    ext_1 = torch.cat((ext_10, ext_11, ext_12, ext_13), dim=0)

    ext_20 = -torch.sin(yaw_rad).unsqueeze(0)
    ext_21 = (torch.cos(yaw_rad) * torch.sin(pitch_rad).unsqueeze(0))
    ext_22 = (torch.cos(yaw_rad) * torch.cos(pitch_rad)).unsqueeze(0)
    ext_23 = z_trans.unsqueeze(0)
    ext_2 = torch.cat((ext_20, ext_21, ext_22, ext_23), dim=0)

    ext_3 = torch.tensor((0,0,0,1), dtype=torch.float32, device=device)

    Ext = torch.vstack((ext_0, ext_1, ext_2, ext_3))
    Ext_inv = torch.linalg.inv(Ext)
    return Ext_inv


def projection(Ext, width, height, aspect_ratio, room_xyz, room_rgb, axis=[3,1,2], depth_test=False, stride=16):
# axis = tupple containing the X,Y,Z correspondences with signs (e.g. 3,-1,-2) 
    Xformed_pc = torch.matmul(Ext, room_xyz)
    X = Xformed_pc[abs(axis[0])-1] * torch.sign(torch.tensor(axis[0]))
    Y = Xformed_pc[abs(axis[1])-1] * torch.sign(torch.tensor(axis[1]))
    Z = Xformed_pc[abs(axis[2])-1] * torch.sign(torch.tensor(axis[2]))
    
    all_proj_x = torch.clamp(
        torch.where(X >= 0,
            (width / (4 * np.pi)) * torch.atan(torch.div(Y, X)) * aspect_ratio + 0.25 * width,
            (width / (4 * np.pi)) * torch.atan(torch.div(Y, X)) * aspect_ratio + 0.75 * width),
        min=0, max=width-1)
    all_proj_y = torch.clamp(
        (height / np.pi) * torch.atan(torch.div(Z, torch.sqrt(torch.pow(X, 2) + torch.pow(Y, 2)))) + 0.5 * height,
        min=0, max=height-1)
    all_proj_z = torch.norm(Xformed_pc[0:3], p=2, dim=0)
    
    rasterized = torch.zeros((height, width, 3), dtype=torch.uint8, device=device)
    if not depth_test:
        rasterized[all_proj_y.long(), all_proj_x.long()] = room_rgb
    else:
        # aux must be Vertices x Width x Height. It is too big, so we process it in smaller chunks using stride.
        if width % stride + height % stride != 0:
            raise ValueError("Stride should be a divisor of both height and width!")
        for y in range(0, height, height//stride):
            for x in range(0, width, width//stride):
                # find the vertices that are projected in this chunk.
                in_chunk = (all_proj_y >= y) & (all_proj_y < y + height//stride) & (all_proj_x >= x) & (all_proj_x < x + width//stride)
                aux = torch.full((in_chunk.sum().item(), height//stride, width//stride), np.inf, dtype=torch.float32, device=device)
                # aux is N(in chunk, so offset is needed) x Width x Height. N index acts as the vertex position/id in the original all_proj and room_rgb arrays.
                aux[torch.arange(in_chunk.sum().item()), all_proj_y[in_chunk].long() - y, all_proj_x[in_chunk].long() - x] = all_proj_z[in_chunk]
                if aux.shape[0] == 0:
                    continue # if no vertices are projected in this chunk
                # aux is initialized with inf, enabling argmin to return position/id of the smallest distance
                occupied = aux.amin(dim=0) != np.inf # amin returns min value
                occupied_indices = torch.argmin(aux, dim=0) # argmin returns min position/id
                # paint the chunk
                rasterized[y:y+height//stride, x:x+width//stride, :][occupied, :] = room_rgb[in_chunk, :][occupied_indices[occupied], :]
    return rasterized


def show_rasterized(rasterized, name="", dilated_prints=False, wait=0) :
    rasterized_cpu = rasterized.cpu().detach().numpy()
    if dilated_prints:
        rasterized_cpu = cv2.dilate(rasterized_cpu, np.ones((3,3), np.uint8))
    cv2.imshow(name, cv2.cvtColor(rasterized_cpu, cv2.COLOR_RGB2BGR))
    cv2.waitKey(wait)
    

def histogram_loss_all(query_img, init_Projected, full_histo=False):
    query_img = query_img.cpu().numpy() # in torch 1.10 we will use torch.histogram
    
    green_hist_query = np.histogram(query_img[:,:,1], bins=256//args.histo_bin_size, range=(0,255), density=True)[0]
    if full_histo:
        red_hist_query = np.histogram(query_img[:,:,0], bins=256//args.histo_bin_size, range=(0,255), density=True)[0]
        blue_hist_query = np.histogram(query_img[:,:,2], bins=256//args.histo_bin_size, range=(0,255), density=True)[0]
    
    hist_losses = []
    for k in init_Projected:
        if k[:,:,1].count_nonzero() < args.min_vertex_count:
            hist_losses.append(float('inf'))
            continue
        
        k = k.cpu().detach().numpy()
        green_hist_proj = np.histogram(k[:,:,1], bins=256//args.histo_bin_size, range=(0,255), density=True)[0]
        if full_histo:
            red_hist_proj = np.histogram(k[:,:,0], bins=256//args.histo_bin_size, range=(0,255), density=True)[0]
            blue_hist_proj = np.histogram(k[:,:,2], bins=256//args.histo_bin_size, range=(0,255), density=True)[0]
    
        rgb_loss = abs(green_hist_query - green_hist_proj).mean()
        if full_histo:
            rgb_loss += abs(red_hist_query - red_hist_proj).mean()
            rgb_loss += abs(blue_hist_query - blue_hist_proj).mean()
            rgb_loss /= 3
        hist_losses.append(rgb_loss)
        
    return hist_losses


def sampling_loss(projected, query_img, sampl_loss='L2'):
    if sampl_loss == 'L1':
        loss = torch.norm(projected.float() - query_img.float(), p=1, dim=2).mean()
    elif sampl_loss == 'L2':
        loss = torch.norm(projected.float() - query_img.float(), p=2, dim=2).mean()
    else:
        raise ValueError(f"sampling loss type = [\'L1\' \'L2\']. Got = {sampl_loss}")    
    return loss


def sampling_loss_constrained(pose, room_bbox, projected, query_img, sampl_loss='L2', penalty_factor=1000):
    if sampl_loss == 'L1':
        loss = torch.norm(projected.float() - query_img.float(), p=1, dim=2).mean()
    elif sampl_loss == 'L2':
        loss = torch.norm(projected.float() - query_img.float(), p=2, dim=2).mean()
    else:
        raise ValueError(f"sampling loss type = [\'L1\' \'L2\']. Got = {sampl_loss}")
    
    # penalize out of "soft" bounding-box (bbox - min_distance_from_end_m) and extreme rotations
    loss += penalty_factor * torch.nn.functional.relu(
        pose[0] - room_bbox['x_max'] + args.min_distance_from_end_m)
    loss += penalty_factor * torch.nn.functional.relu(
        room_bbox['x_min'] + args.min_distance_from_end_m - pose[0])
    
    loss += penalty_factor * torch.nn.functional.relu(
        pose[2] - room_bbox['z_max'] + args.min_distance_from_end_m)
    loss += penalty_factor * torch.nn.functional.relu(
        room_bbox['z_min'] + args.min_distance_from_end_m - pose[2])
    
    loss += penalty_factor * torch.nn.functional.relu(
        pose[1] - room_bbox['y_max'] + args.min_dist_from_ceiling_m)
    loss += penalty_factor * torch.nn.functional.relu(
        room_bbox['y_min'] + args.min_dist_from_floor_m - pose[1])
    
    loss += penalty_factor * torch.nn.functional.relu(
        pose[4] - args.max_pitch_deg * np.pi / 180.0)
    loss += penalty_factor * torch.nn.functional.relu(
        -args.max_pitch_deg * np.pi / 180.0 - pose[4])
    
    loss += penalty_factor * torch.nn.functional.relu(
        pose[5] - args.max_roll_deg * np.pi / 180.0)
    loss += penalty_factor * torch.nn.functional.relu(
        -args.max_roll_deg * np.pi / 180.0 - pose[5])
    return loss


def calculate_metrics(current_pose):
    with open(args.query_img_poses, "r") as poses_csv:
        lines = poses_csv.readlines()
    query_pose_index = int(args.query_img.replace("/","\\").split("\\")[-1].split("_")[0])
    line = lines[query_pose_index + 1].split(",")
    query_pose = [float(line[1]), float(line[2]), float(line[3]), float(line[4][:-1]), 0, 0]
    query_pose = torch.tensor(query_pose, device=device)
    L2 = torch.norm(current_pose[0:3] - query_pose[0:3], p=2)
    Angular_dist = torch.abs(current_pose[3] - query_pose[3]) # only for yaw
    if Angular_dist > np.pi: Angular_dist = 2*np.pi - Angular_dist
    return L2, Angular_dist


def save_rasterized(rasterized, path, dilated_prints=False):
    rasterized_cpu = rasterized.cpu().detach().numpy()
    if dilated_prints:
        rasterized_cpu = cv2.dilate(rasterized_cpu, np.ones((3,3), np.uint8))
    cv2.imwrite(path, cv2.cvtColor(rasterized_cpu, cv2.COLOR_BGR2RGB))


def time_from(start_time, description, debug=True):
    end_time = time.time() - start_time
    delta_str = str(datetime.timedelta(seconds=int(end_time)))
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
    parser.add_argument("--query_img", required=True, help="path of query perspective rgb image")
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
    parser.add_argument("--min_vertex_count", default=400, type=int,
        help="minimum number of pointcloud's vertices visible from this pose to be considered a valid pose")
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
    parser.add_argument("--axis", nargs=3, default=[3,1,2], type=int,
        help="list containing the X,Y,Z correspondences with signs (e.g. 3 -1 -2)")
    parser.add_argument("--depth_test", action="store_true", help="flag to perform depth testing in projection (PAINFULLY SLOW!)")
    parser.add_argument("--stride", default=16, type=int, help="Used in projection to process small chunks of the pointcloud in parallel. \
        It must be a divisor of both width and height. (valid only for --depth_test")
    parser.add_argument("--full_histo", action="store_true", help="flag to calculate histrogram-loss for all the color channels. \
        By default, it calculates histogram only for the green color.")
    parser.add_argument("--dilated_prints", action="store_true", help="flag to use dilation in image outputs.")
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
    main(args)
    time_from(tt, "TOTAL")