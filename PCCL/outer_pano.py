################################
### CERTH Drakoulis, Pattas
################################
'''
    X = Right axis
    Y = Down axis
    Z = Forward axis
'''
import pccl_pano
import pccl_utils
import time
import os
from configargparse import ArgumentParser
import random
import pprint
import numpy as np
from plyfile import PlyData, PlyElement
import torch
from open_gopro import GoPro
from goprocam import GoProCamera

if __name__ == "__main__":
    script_name = os.path.basename(__file__)
    parser = ArgumentParser(description = script_name)
    parser.add_argument("--config", is_config_file=True, help="config file")
    parser.add_argument("--debug", action="store_true", help="save various intermediate files")
    parser.add_argument("--output_dir", required=True, help="path where to save output files")
    parser.add_argument("--seed", default=161053, type=int, help="rng seed")
    parser.add_argument("--save_init_poses", action="store_true", help="flag to save initial poses into a .ply")
    parser.add_argument("--save_best", action="store_true", help="flag to save best.png and best.csv")
    parser.add_argument("--show_projections", action="store_true", help="flag to show the rasterized pointcloud projections")
    parser.add_argument("--show_best_histo", action="store_true", help="flag to show the K best poses after histogram loss")
    parser.add_argument("--show_optimization", action="store_true", help="flag to view the optimization as it progresses")
    parser.add_argument("--torch_device", default="cuda", help="[\'cpu\' \'cuda\' \'cuda:0\' etc...]")
    parser.add_argument("--room_ply", required=True, help="path of input room colored pointcloud")
    parser.add_argument("--query_img", required=True, help="path of query perspective rgb image")
    parser.add_argument("--query_img_poses", help="path to .csv file containing the poses of the query images")
    parser.add_argument("--min_distance_from_end_m", default=1.0, type=float, help="min distance from ray's end or bounding-box \
        (for the bounding-box case, it means along the X (left-right) and Z (forward-backwards) axes)")
    parser.add_argument("--min_distance_between_poses_m", default=1.0, type=float, help="")
    parser.add_argument("--min_dist_from_floor_m", default=1.0, type=float, help="minimum acceptable distance from floor")
    parser.add_argument("--min_dist_from_ceiling_m", default=1.0, type=float, help="minimum acceptable distance from ceiling")
    parser.add_argument("--min_pitch_deg", default=0, type=float, help="look up-down")
    parser.add_argument("--max_pitch_deg", default=8.0, type=float, help="look up-down")
    parser.add_argument("--min_roll_deg", default=0, type=float, help="lean left-right")
    parser.add_argument("--max_roll_deg", default=8.0, type=float, help="lean left-right")
    parser.add_argument("--init_T", default=100, type=int, help="initial number of translations to test")
    parser.add_argument("--init_max_attempts", default=300, type=int, help="max attempts to find init_T-feasible translations")
    parser.add_argument("--init_views_per_T", default=6, type=int,
        help="how many views to take around the yaw-axis of each translation \n(one view every 360/init_views_per_T degrees)")
    parser.add_argument("--best_K", default=10, type=int, help="first stage's best(histogram) number of poses to keep")
    parser.add_argument("--histo_bin_size", default=3, type=int, help="histogram's bin size")
    parser.add_argument("--itters", default=100, type=int, help="gradient-descend max itterations per pose")
    parser.add_argument("--lr", default=0.04, type=float, help="initial learning-rate")
    parser.add_argument("--sampl_loss", default='L2', help="sampling loss type [\'L1\' \'L2\']")
    parser.add_argument("--penalty_factor", default=100, type=float,
        help="loss penalty factor for bounding-box and rotation constraints. Applies only for --constrained_optimization")
    parser.add_argument("--scheduler", default='cos', help="scheduler type [\'no\' \'rop\' \'step\' \'cos\']")
    parser.add_argument("--rendering_width", default=512, type=int,
        help="rasterization / rendering opperations will be done in this resolution across the pipeline")
    parser.add_argument("--dilate_outs", action="store_true", help="flag to apply pixel dilation to all image outputs.")
    parser.add_argument("--full_histo", action="store_true", help="flag to calculate histrogram-loss for all the color channels. \
        By default, it calculates histogram only for the green color.")
    parser.add_argument("--skip_histo", action="store_true", help="flag to skip histogram stage.")
    args = parser.parse_args()
    
    if args.output_dir: pccl_utils.mkdir(args.output_dir)
    device = torch.device("cpu") if not torch.cuda.is_available() else torch.device(args.torch_device)
    random.seed(args.seed)
    
    logger = pccl_utils.setup_logger(name = "logger", save_dir = args.output_dir, filename = script_name + ".log")
    print("\nSTART...")
    logger.info("\nSTART...")
    print("\nArguments:{}".format(pprint.pformat(args.__dict__)))
    logger.info("\nArguments:{}".format(pprint.pformat(args.__dict__)))
    
    # Load ply and calculate bbox
    t0 = time.time()
    room_ply = np.array(PlyData.read(args.room_ply)["vertex"])
    room_xyz = np.stack((room_ply['x'],room_ply['y'],room_ply['z'],np.ones((room_ply.shape[0],),dtype=float)), axis=1).T
    room_bbox = pccl_utils.bbox(room_xyz)
    room_xyz = torch.tensor(room_xyz, dtype=torch.float32, device=device)
    room_rgb = np.stack((room_ply['red'],room_ply['green'],room_ply['blue']), axis=1)
    room_rgb = torch.tensor(room_rgb, dtype=torch.float32, device=device)
    pccl_utils.time_from(t0, "LOAD PLY", logger, args.debug)
    
    # Create initial poses
    t1 = time.time()
    init_Poses = pccl_utils.initial_poses_from_pc(room_bbox, args, device)
    pccl_utils.time_from(t1, "INITIAL POSES", logger, args.debug)
    if args.save_init_poses:
        vertex = np.array([tuple(i) for i in init_Poses],
            dtype=[('x', 'f4'), ('y', 'f4'), ('z', 'f4'), ('yaw', 'f4'), ('pitch', 'f4'), ('roll', 'f4')])
        el = PlyElement.describe(vertex, 'vertex')
        PlyData([el], text=True).write(os.path.join(args.output_dir, "init_Poses" + ".ply"))
    
    gopro = GoPro()
    gopro.open()
    goproCamera = GoProCamera.GoPro()
    goproCamera.downloadLastMedia(goproCamera.take_photo())
    
    # Localization
    dx, dy, dz, dyaw, dpitch, droll = pccl_pano.pccl_pano(args, logger, room_xyz, room_rgb, room_bbox, init_Poses)
    print("")
    logger.info("")
    