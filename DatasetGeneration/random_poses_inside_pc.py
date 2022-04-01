from configargparse import ArgumentParser
import os
import numpy as np
import random
from plyfile import PlyData, PlyElement
import logging
import pprint
import torch

def main(args):
    room_ply = PlyData.read(args.room_ply)["vertex"]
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
            np.clip(random.uniform(args.y_trans_min_m, args.y_trans_max_m) * (random.getrandbits(1) * 2 - 1),
                    a_min=room_bbox['y_min'], a_max=room_bbox['y_max']),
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
            
    init_P = torch.tensor(init_P, dtype=torch.float32, device=args.device)

    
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
    parser.add_argument("--room_ply", required=True, help="path of input room colored pointcloud")
    parser.add_argument("--init_max_attempts", default=400, type=int, help="max attempts to find init_T-feasible translations")
    parser.add_argument("--init_T", default=20, type=int, help="initial number of translations to test")
    parser.add_argument("--init_views_per_T", default=8, type=int,
        help="how many views to take around the yaw-axis of each translation \n(one view every 360/init_views_per_T degrees)")
    parser.add_argument("--min_distance_from_end_m", default=1.0, type=float, help="min distance from ray's end or bounding-box \
        (for the bounding-box case, it means along the X (left-right) and Z (forward-backwards) axes)")
    parser.add_argument("--min_distance_between_poses_m", default=1.0, type=float, help="")
    parser.add_argument("--y_trans_min_m", default=0.0, type=float, help="minimum translation along the Y (up-down) axis")
    parser.add_argument("--y_trans_max_m", default=1.0, type=float, help="maximum translation along the Y (up-down) axis")
    parser.add_argument("--min_pitch_deg", default=0, type=float, help="look up-down")
    parser.add_argument("--max_pitch_deg", default=10.0, type=float, help="look up-down")
    parser.add_argument("--min_roll_deg", default=0, type=float, help="lean left-right")
    parser.add_argument("--max_roll_deg", default=10.0, type=float, help="lean left-right")
    parser.add_argument("--debug", action="store_true", help="save various intermediate files")
    parser.add_argument("--torch_device", default="cuda", help="[\'cpu\' \'cuda\' \'cuda:0\' etc...]")
    args = parser.parse_args()

    logger = setup_logger(name = "logger", save_dir = args.output_dir, filename = script_name + ".log")
    device = torch.device("cpu") if not torch.cuda.is_available() else torch.device(args.torch_device)
    random.seed(args.seed)
    print("\nSTART!\n\nArguments:{}".format(pprint.pformat(args.__dict__)))
    logger.info("\nSTART!\n\nArguments:{}".format(pprint.pformat(args.__dict__)))

    main(args)
    

    
