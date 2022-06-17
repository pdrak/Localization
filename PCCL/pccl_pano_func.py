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
#import glob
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

def pccl_pano(args_inner, device, logger, room_xyz, room_rgb, room_bbox):
    # Open query image
    query_img = cv2.cvtColor(cv2.imread(args_inner.query_img, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
    
    # Create initial random poses
    t1 = time.time()
    if args_inner.init_point_xyz:
        init_Poses = initial_poses_around_a_point(room_bbox, args_inner, logger, device)
    elif args_inner.room_exr:
        init_Poses = initial_poses_from_exr(room_bbox, args_inner, logger, device)
    else:
        init_Poses = initial_poses_from_pc(room_bbox, args_inner, logger, device)
    time_from(t1, "INITIAL POSES", logger, args_inner.debug)

    if args_inner.save_init_poses:
        vertex = np.array([tuple(i) for i in init_Poses],
            dtype=[('x', 'f4'), ('y', 'f4'), ('z', 'f4'), ('yaw', 'f4'), ('pitch', 'f4'), ('roll', 'f4')])
        el = PlyElement.describe(vertex, 'vertex')
        PlyData([el], text=True).write(os.path.join(args_inner.output_dir, "init_Poses" + args_inner.query_img.split("\\")[-1].split("__")[0] + ".ply"))

    width = args_inner.rendering_width
    aspect_ratio = query_img.shape[1] / query_img.shape[0]
    height = int(width/aspect_ratio)
    aspect_ratio = width / height
    if query_img.shape[1] != width: query_img = cv2.resize(query_img, (width, height), interpolation=cv2.INTER_LANCZOS4)
    query_img = torch.tensor(query_img, dtype=torch.float32, device=device)

    if not args_inner.skip_histo:
        # Project pointcloud and calculate its histogramm loss
        t2 = time.time()
        hist_loss = []
        for pose in init_Poses:
            extrinsics = calculate_extrinsics(pose, device)
            projected = projection(extrinsics, query_img, width, height, room_xyz, device, axis=args_inner.axis)
            hist_loss.append(histogram_loss(query_img, projected, args_inner))
            if args_inner.show_projections: show_or_save(room_rgb, extrinsics, width, height, room_xyz, device, args_inner.axis, args_inner.dilate_outs, name="--show_projections")   

        # Sort initial_poses by histogram loss and pick the k-best  
        init_Poses = [x for _,x in sorted(zip(hist_loss, init_Poses), key=lambda y: y[0])][0:args_inner.best_K]
        time_from(t2, "HISTOGRAMS", logger, args_inner.debug)
        
        if args_inner.show_best_histo:
            sorted_indices = [x for _,x in sorted(zip(hist_loss, range(len(hist_loss))), key=lambda y: y[0])][0:args_inner.best_K]
            sorted_hist_loss = sorted(hist_loss)
            for i, m, n in zip(sorted_indices, sorted_hist_loss, init_Poses):
                if args_inner.query_img_poses:
                    metric = calculate_metrics(n, args_inner, device)
                    print(f"id: {i}     histogramm loss: {m}     Metric L2 (m): {metric[0].item()} Angular Distance (rad): {metric[1].item()}")
                    logger.info(f"id: {i}     histogramm loss: {m}     Metric L2 (m): {metric[0].item()} Angular Distance (rad): {metric[1].item()}")
                else:
                    print(f"id: {i}     histogramm loss: {m}")
                    logger.info(f"id: {i}     histogramm loss: {m}")
                show_or_save(room_rgb, calculate_extrinsics(n, device), width, height, room_xyz, device, args_inner.axis, args_inner.dilate_outs, name="--show_best_histo")

    # Optimization
    best_loss = torch.tensor(float('inf'), device=device)
    best_pose = None
    for i in range(len(init_Poses)):
        t3 = time.time()
        pose = init_Poses[i]
        pose.requires_grad_()
        opt = torch.optim.Adam([pose], lr=args_inner.lr, amsgrad=True)
        
        if args_inner.scheduler == 'no':
            pass # no lr scheduler
        elif args_inner.scheduler == 'rop':
            sch = torch.optim.lr_scheduler.ReduceLROnPlateau(opt, factor=0.25)
        elif args_inner.scheduler == 'step':
            sch = torch.optim.lr_scheduler.StepLR(opt, step_size=args_inner.itters//2, gamma=0.25)
        elif args_inner.scheduler == 'cos':
            sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=args_inner.itters)
        else:
            raise ValueError(f"scheduler type [\'no\' \'rop\' \'step\' \'cos\']. Got = {args_inner.scheduler}")
        
        for j in range(args_inner.itters):
            opt.zero_grad()
            extrinsics = calculate_extrinsics(pose, device)
            projected = projection(extrinsics, query_img, width, height, room_xyz, device, axis=args_inner.axis)
            if args_inner.constrained_optimization:
                loss = sampling_loss_constrained(room_rgb, projected, pose, room_bbox, args_inner, args_inner.sampl_loss, args_inner.penalty_factor)
            else:
                loss = sampling_loss(room_rgb, projected, args_inner.sampl_loss)
            loss.backward()
            
            backup_pose = pose.detach().clone()
            opt.step()
            if torch.isnan(pose).sum() > 0:
                pose = backup_pose
                break
            
            if args_inner.scheduler != 'no': sch.step(metrics=loss) if args_inner.scheduler == 'rop' else sch.step()

            if args_inner.show_optimization:
                if j % 2 != 0: continue
                print(f"\nPose: {i}     Itteration: {j}     Loss: {loss.item()}     Pose: {pose.cpu().detach().numpy()}")
                logger.info(f"\nPose: {i}     Itteration: {j}     Loss: {loss.item()}     Pose: {pose.cpu().detach().numpy()}")
                if args_inner.query_img_poses:
                    metric = calculate_metrics(pose, args_inner, device)
                    print(f"Metric L2 (m): {metric[0].item()} Angular Distance (rad): {metric[1].item()}")
                    logger.info(f"Metric L2 (m): {metric[0].item()} Angular Distance (rad): {metric[1].item()}")
                show_or_save(room_rgb, extrinsics, width, height, room_xyz, device, args_inner.axis, args_inner.dilate_outs, name="--show_optimization", wait=1)
        
        if loss < best_loss:
            best_loss = loss
            best_pose = pose
        #time_from(t3, f"POSE OPT {i}", logger, args_inner.debug)
    
    # Print best
    print(f"\nBest pose: {best_pose.cpu().detach().numpy()}     Loss: {best_loss.item()}")
    logger.info(f"\nBest pose: {best_pose.cpu().detach().numpy()}     Loss: {best_loss.item()}")
    if args_inner.query_img_poses:
        best_metric = calculate_metrics(best_pose, args_inner, device)
        print(f"Metric L2 (m): {best_metric[0].item()} Angular Distance (rad): {best_metric[1].item()}")
        logger.info(f"Metric L2 (m): {best_metric[0].item()} Angular Distance (rad): {best_metric[1].item()}")
    
    t4 = time.time()
    # Save best pose as image
    f_base = os.path.join(args_inner.output_dir, "best" + args_inner.query_img.split("\\")[-1].split("__")[0])
    show_or_save(room_rgb, calculate_extrinsics(best_pose, device), width, height, room_xyz, device, args_inner.axis, args_inner.dilate_outs,
        path = f_base + ".png")
    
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
        if args_inner.query_img_poses:
            writer.writerow([str(best_metric)])
    time_from(t4, f"FILE SAVES", logger, args_inner.debug)
    return best_pose[:3].cpu().detach().numpy()


    ### END OF MAIN ###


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
            or room_bbox['y_min'] + args_inner.min_dist_from_floor_m > room_bbox['y_max'] - args_inner.min_dist_from_ceiling_m \
            or room_bbox['z_min'] + args_inner.min_distance_from_end_m > room_bbox['z_max'] - args_inner.min_distance_from_end_m:
            break
        
        vertex = (
            random.uniform(room_bbox['x_min'] + args_inner.min_distance_from_end_m, room_bbox['x_max'] - args_inner.min_distance_from_end_m),
            random.uniform(room_bbox['y_min'] + args_inner.min_dist_from_floor_m, room_bbox['y_max'] - args_inner.min_dist_from_ceiling_m),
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


def calculate_extrinsics(k, device):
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


def projection(extrinsics, query_img, width, height, room_xyz, device, axis=[3,1,2]):
    '''
        axis = tupple containing the X,Y,Z correspondences with signs (e.g. 3,-1,-2) 
    '''
    Xformed_pc = torch.matmul(extrinsics, room_xyz)
    X = Xformed_pc[abs(axis[0])-1] * torch.sign(torch.tensor(axis[0]))
    Y = Xformed_pc[abs(axis[1])-1] * torch.sign(torch.tensor(axis[1]))
    Z = Xformed_pc[abs(axis[2])-1] * torch.sign(torch.tensor(axis[2]))
    
    eps = torch.full(X.shape, 1e-8, device=device)
    all_proj_x = torch.where(X > 0,
        (width / (2 * np.pi)) * torch.atan(torch.div(Y, X)) / (0.5*width) - 0.5,
        (width / (2 * np.pi)) * torch.atan(torch.div(Y, torch.where(X==0, eps, X))) / (0.5*width) + 0.5)
    all_proj_y = (height / np.pi) * torch.atan(torch.div(Z,
        torch.sqrt(torch.pow(X, 2) + torch.pow(Y, 2)) + 1e-8)) / (0.5*height)
    
    rasterized = fn.grid_sample(
        input = query_img.permute(2,0,1).unsqueeze(0),
        grid = torch.vstack((all_proj_x, all_proj_y)).permute(1,0).unsqueeze(0).unsqueeze(0),
        padding_mode = 'zeros',
        mode = 'bilinear',
        align_corners = False)
    
    return torch.clamp(rasterized.permute(0,2,3,1).squeeze(0).squeeze(0), min=0, max=255)
    

def histogram_loss(query_img, projected, args_inner):
    query_img = query_img.cpu().numpy() # in torch 1.10 we will use torch.histogram
    
    green_hist_query = np.histogram(query_img[:,:,1], bins=256//args_inner.histo_bin_size, range=(0,255), density=True)[0]
    if args_inner.full_histo:
        red_hist_query = np.histogram(query_img[:,:,0], bins=256//args_inner.histo_bin_size, range=(0,255), density=True)[0]
        blue_hist_query = np.histogram(query_img[:,:,2], bins=256//args_inner.histo_bin_size, range=(0,255), density=True)[0]
    
    projected = projected.cpu().detach().numpy()
    green_hist_proj = np.histogram(projected[:,1], bins=256//args_inner.histo_bin_size, range=(0,255), density=True)[0]
    if args_inner.full_histo:
        red_hist_proj = np.histogram(projected[:,0], bins=256//args_inner.histo_bin_size, range=(0,255), density=True)[0]
        blue_hist_proj = np.histogram(projected[:,2], bins=256//args_inner.histo_bin_size, range=(0,255), density=True)[0]

    rgb_loss = abs(green_hist_query - green_hist_proj).mean()
    if args_inner.full_histo:
        rgb_loss += abs(red_hist_query - red_hist_proj).mean()
        rgb_loss += abs(blue_hist_query - blue_hist_proj).mean()
        rgb_loss /= 3
        
    return rgb_loss


def sampling_loss(room_rgb, projected, args_inner, sampl_loss='L2'):
    if sampl_loss == 'L1':
        loss = torch.norm(projected - room_rgb, p=1, dim=1).mean()
    elif sampl_loss == 'L2':
        loss = torch.norm(projected - room_rgb, p=2, dim=1).mean()
    else:
        raise ValueError(f"sampling loss type = [\'L1\' \'L2\']. Got = {sampl_loss}")
    return loss


def sampling_loss_constrained(room_rgb, projected, pose, room_bbox, args_inner, sampl_loss='L2', penalty_factor=1000):
    if sampl_loss == 'L1':
        loss = torch.norm(projected - room_rgb, p=1, dim=1).mean()
    elif sampl_loss == 'L2':
        loss = torch.norm(projected - room_rgb, p=2, dim=1).mean()
    else:
        raise ValueError(f"sampling loss type = [\'L1\' \'L2\']. Got = {sampl_loss}")
    
    # penalize out of "soft" bounding-box (bbox - min_distance_from_end_m) and extreme rotations
    loss += penalty_factor * fn.relu(
        pose[0] - room_bbox['x_max'] + args_inner.min_distance_from_end_m)
    loss += penalty_factor * fn.relu(
        room_bbox['x_min'] + args_inner.min_distance_from_end_m - pose[0])
    
    loss += penalty_factor * fn.relu(
        pose[2] - room_bbox['z_max'] + args_inner.min_distance_from_end_m)
    loss += penalty_factor * fn.relu(
        room_bbox['z_min'] + args_inner.min_distance_from_end_m - pose[2])
    
    loss += penalty_factor * fn.relu(
        pose[1] - room_bbox['y_max'] + args_inner.min_dist_from_ceiling_m)
    loss += penalty_factor * fn.relu(
        room_bbox['y_min'] + args_inner.min_dist_from_floor_m - pose[1])
    
    loss += penalty_factor * fn.relu(
        pose[4] - args_inner.max_pitch_deg * np.pi / 180.0)
    loss += penalty_factor * fn.relu(
        -args_inner.max_pitch_deg * np.pi / 180.0 - pose[4])
    
    loss += penalty_factor * fn.relu(
        pose[5] - args_inner.max_roll_deg * np.pi / 180.0)
    loss += penalty_factor * fn.relu(
        -args_inner.max_roll_deg * np.pi / 180.0 - pose[5])
    return loss


def calculate_metrics(current_pose, args_inner, device):
    with open(args_inner.query_img_poses, "r") as poses_csv:
        lines = poses_csv.readlines()
    query_pose_index = int(args_inner.query_img.replace("/","\\").split("\\")[-1].split("_")[0])
    line = lines[query_pose_index + 1].split(",")
    query_pose = [float(line[1]), float(line[2]), float(line[3]), float(line[4][:-1]), 0, 0]
    query_pose = torch.tensor(query_pose, device=device)
    L2 = torch.norm(current_pose[0:3] - query_pose[0:3], p=2)
    Angular_dist = torch.abs(current_pose[3] - query_pose[3]) # only for yaw
    if Angular_dist > np.pi: Angular_dist = 2*np.pi - Angular_dist
    return L2, Angular_dist


def show_or_save(projected, extrinsics, width, height, room_xyz, device, axis=[3,1,2], dilate_outs=False, name="", wait=0, path="") :
    '''
        axis = tupple containing the X,Y,Z correspondences with signs (e.g. 3,-1,-2)
        projected = either the vertex colors (room_rgb) or the pointcloud-sampled query (projected)
    ''' 
    Xformed_pc = torch.matmul(extrinsics, room_xyz)
    X = Xformed_pc[abs(axis[0])-1] * torch.sign(torch.tensor(axis[0]))
    Y = Xformed_pc[abs(axis[1])-1] * torch.sign(torch.tensor(axis[1]))
    Z = Xformed_pc[abs(axis[2])-1] * torch.sign(torch.tensor(axis[2]))
    
    eps = torch.full(X.shape, 1e-8, device=device)
    all_proj_x = torch.clamp(torch.where(X > 0,
        (width / (2 * np.pi)) * torch.atan(torch.div(Y, X)) + width * 0.25,
        (width / (2 * np.pi)) * torch.atan(torch.div(Y, torch.where(X==0, eps, X))) + width * 0.75),
    min = 0, max = width - 1)
    all_proj_y = torch.clamp(
        (height / np.pi) * torch.atan(torch.div(Z, 
            torch.sqrt(torch.pow(X, 2) + torch.pow(Y, 2)) + 1e-8)) + 0.5 * height,
    min = 0, max = height - 1)
    
    img = torch.zeros((height, width, 3), dtype=torch.uint8, device=device)
    img[all_proj_y.long(),all_proj_x.long()] = projected.type(torch.uint8)
    
    img = img.cpu().detach().numpy()
    if dilate_outs: img = cv2.dilate(img, np.ones((3,3), np.uint8))
    if path != "":
        cv2.imwrite(path, cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    else:
        cv2.imshow(name, cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
        cv2.waitKey(wait)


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


# if __name__ == "__main__":
#     script_name = os.path.basename(__file__)
#     parser = ArgumentParser(description = script_name)
#     parser.add_argument("--config", is_config_file=True, help="config file")
#     parser.add_argument("--debug", action="store_true", help="save various intermediate files")
#     parser.add_argument("--output_dir", required=True, help="path where to save output files")
#     parser.add_argument("--seed", default=161053, type=int, help="rng seed")
    
#     parser.add_argument("--save_init_poses", action="store_true", help="flag to save initial poses into a .ply")
#     parser.add_argument("--show_projections", action="store_true", help="flag to show the rasterized pointcloud projections")
#     parser.add_argument("--show_best_histo", action="store_true", help="flag to show the K best poses after histogram loss")
#     parser.add_argument("--show_optimization", action="store_true", help="flag to view the optimization as it progresses")
#     parser.add_argument("--torch_device", default="cuda", help="[\'cpu\' \'cuda\' \'cuda:0\' etc...]")
#     parser.add_argument("--room_ply", required=True, help="path of input room colored pointcloud")
#     parser.add_argument("--room_exr",
#         help="path of input room's depth .exr. If it exists, it calculates the initial poses by sampling pixels on this image \
#         instead of picking random locations inside the room pointcloud's bounding-box")
#     parser.add_argument("--query_img", required=True, help="path of query perspective rgb image")
#     parser.add_argument("--query_img_poses", help="path to .csv file containing the poses of the query images")
#     parser.add_argument("--max_valid_depth_m", default=10.0, type=float,
#         help="max valid value of input depth image (in meters, valid only for creating initial poses with --room_exr)")
#     parser.add_argument("--min_distance_from_end_m", default=1.0, type=float, help="min distance from ray's end or bounding-box \
#         (for the bounding-box case, it means along the X (left-right) and Z (forward-backwards) axes)")
#     parser.add_argument("--min_distance_between_poses_m", default=1.0, type=float, help="")
#     parser.add_argument("--min_dist_from_floor_m", default=1.0, type=float, help="minimum acceptable distance from floor")
#     parser.add_argument("--min_dist_from_ceiling_m", default=1.0, type=float, help="minimum acceptable distance from ceiling")
#     parser.add_argument("--min_pitch_deg", default=0, type=float, help="look up-down")
#     parser.add_argument("--max_pitch_deg", default=8.0, type=float, help="look up-down")
#     parser.add_argument("--min_roll_deg", default=0, type=float, help="lean left-right")
#     parser.add_argument("--max_roll_deg", default=8.0, type=float, help="lean left-right")
#     parser.add_argument("--init_T", default=20, type=int, help="initial number of translations to test")
#     parser.add_argument("--better_distribution", action="store_true",
#         help="flag to sample from a distribution that mitigates the effect of outwards diminishing points density. \
#         (valid only for creating initial poses with --room_exr)")
#     parser.add_argument("--init_max_attempts", default=400, type=int, help="max attempts to find init_T-feasible translations")
#     parser.add_argument("--init_views_per_T", default=8, type=int,
#         help="how many views to take around the yaw-axis of each translation \n(one view every 360/init_views_per_T degrees)")
#     parser.add_argument("--best_K", default=10, type=int, help="first stage's best(histogram) number of poses to keep")
#     parser.add_argument("--histo_bin_size", default=2, type=int, help="histogram's bin size")
#     parser.add_argument("--itters", default=150, type=int, help="gradient-descend max itterations per pose")
#     parser.add_argument("--lr", default=0.05, type=float, help="initial learning-rate")
#     parser.add_argument("--sampl_loss", default='L2', help="sampling loss type [\'L1\' \'L2\']")
#     parser.add_argument("--constrained_optimization", action="store_true",
#         help="flag to enforce optimized pose to fall inside the room's bounding-box")
#     parser.add_argument("--penalty_factor", default=100000, type=float,
#         help="loss penalty factor for bounding-box and rotation constraints. Applies only for --constrained_optimization")
#     parser.add_argument("--scheduler", default='cos', help="scheduler type [\'no\' \'rop\' \'step\' \'cos\']")
#     parser.add_argument("--rendering_width", default=512, type=int,
#         help="rasterization / rendering opperations will be done in this resolution across the pipeline")
#     parser.add_argument("--dilate_outs", action="store_true", help="flag to apply pixel dilation to all image outputs.")
#     parser.add_argument("--axis", nargs=3, default=[3,1,2], type=int,
#         help="list containing the X,Y,Z correspondences with signs (e.g. 3 -1 -2)")
#     parser.add_argument("--full_histo", action="store_true", help="flag to calculate histrogram-loss for all the color channels. \
#         By default, it calculates histogram only for the green color.")
#     parser.add_argument("--green_opt", action="store_true", help="flag to calculate loss on the green channel only. \
#         By default, it calculates loss on rgb.")
#     parser.add_argument("--skip_histo", action="store_true", help="flag to skip histogram stage.")
#     parser.add_argument("--init_point_xyz", nargs=3, type=float,
#         help="list containing the coordinates of the center point around which the algorithm will search for random initial points (e.g. 3.1 -1.2 2.0).")
#     parser.add_argument("--init_point_max_translation_m", default=2.0, type=float,
#         help="max translation around the --init_point_xyz point to search for random initial points")

#     args_inner = parser.parse_args()
#     if args_inner.output_dir: mkdir(args_inner.output_dir)
#     device = torch.device("cpu") if not torch.cuda.is_available() else torch.device(args_inner.torch_device)
#     random.seed(args_inner.seed)
#     logger = setup_logger(name = "logger", save_dir = args_inner.output_dir, filename = script_name + ".log")

#     print("\nSTART!\n\nArguments:{}".format(pprint.pformat(args_inner.__dict__)))
#     logger.info("\nSTART!\n\nArguments:{}".format(pprint.pformat(args_inner.__dict__)))
#     tt = time.time()

#     t0 = time.time()
#     room_ply = np.array(PlyData.read(args_inner.room_ply)["vertex"])
#     #np.random.shuffle(room_ply)
#     #room_ply = np.array_split(room_ply,1,axis=0)[0]
#     room_xyz = np.stack((room_ply['x'],room_ply['y'],room_ply['z'],np.ones((room_ply.shape[0],),dtype=float)), axis=1).T
#     room_bbox = {
#         "x_min": room_xyz[0].min(),
#         "x_max": room_xyz[0].max(),
#         "y_min": room_xyz[1].min(),
#         "y_max": room_xyz[1].max(),
#         "z_min": room_xyz[2].min(),
#         "z_max": room_xyz[2].max()
#     }
#     room_xyz = torch.tensor(room_xyz, dtype=torch.float32, device=device)
#     room_rgb = np.stack((room_ply['red'],room_ply['green'],room_ply['blue']), axis=1)
#     room_rgb = torch.tensor(room_rgb, dtype=torch.float32, device=device)

#     pccl_pano(args_inner, device, logger, room_xyz, room_rgb, room_bbox)
#     time_from(tt, "TOTAL")
#     ### END OF FILE ###