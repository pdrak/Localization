import argparse
import builtins
import math
import os
import ssl
import urllib
import os.path
import random
import shutil
import time
import warnings
import torch
import torch.hub
torch.hub.set_dir(".")
import torch.nn.parallel
import torch.backends.cudnn as cudnn
import torch.distributed as dist
import torch.optim
import torch.multiprocessing as mp
import torch.utils.data
import torch.utils.data.distributed
import torchvision.models as models

from args import InferenceArgs
from datetime import datetime
from gps2distance import gps2distance

import numpy as np
from dataset.VIGOR import VIGOR
from dataset.CVUSA import CVUSA
from dataset.CVACT import CVACT
from dataset.RoadSegment import RoadSegment
from dataset.Navacerrada import Navacerrada
from model.TransGeo import TransGeo
from criterion.soft_triplet import SoftTripletBiLoss
from dataset.global_sampler import DistributedMiningSampler,DistributedMiningSamplerVigor
from criterion.sam import SAM
from ptflops import get_model_complexity_info

os.environ["CUDA_DEVICE_ORDER"] = "PCI_BUS_ID"
os.environ["CUDA_VISIBLE_DEVICES"] = "0" 

model_names = sorted(name for name in models.__dict__
    if name.islower() and not name.startswith("__")
    and callable(models.__dict__[name]))

parser = argparse.ArgumentParser(description='PyTorch ImageNet Training')

parser.add_argument('-j', '--workers', default=1, type=int, metavar='N',
                    help='number of data loading workers (default: 32)')
parser.add_argument('--epochs', default=200, type=int, metavar='N',
                    help='number of total epochs to run')
parser.add_argument('--start_epoch', default=0, type=int, metavar='N',
                    help='manual epoch number (useful on restarts)')
parser.add_argument('-b', '--batch_size', default=256, type=int,
                    metavar='N',
                    help='mini-batch size (default: 256), this is the total '
                         'batch size of all GPUs on the current node when '
                         'using Data Parallel or Distributed Data Parallel')
parser.add_argument('--lr', '--learning_rate', default=0.03, type=float,
                    metavar='LR', help='initial learning rate', dest='lr')
parser.add_argument('--schedule', default=[120, 160], nargs='*', type=int,
                    help='learning rate schedule (when to drop lr by 10x)')
parser.add_argument('--momentum', default=0.9, type=float, metavar='M',
                    help='momentum of SGD solver')
parser.add_argument('--wd', '--weight_decay', default=0, type=float,
                    metavar='W', help='weight decay (default: 1e-4)',
                    dest='weight_decay')
parser.add_argument('-p', '--print_freq', default=10, type=int,
                    metavar='N', help='print frequency (default: 10)')
parser.add_argument('--resume', default='.', type=str, metavar='PATH',
                    help='path to latest checkpoint (default: none)')
parser.add_argument('--save_path', default='.', type=str, metavar='PATH',
                    help='path to save checkpoint (default: none)')

### OUR ARGUMENTS ###

parser.add_argument('--download_data', action='store_true',
                    help='whether to allow TransGeo to download satellite data or use predownloaded data')

parser.add_argument('--download_folder', default='./satellite_download', type=str, metavar='DOWNLOAD_FOLDER',
                    help='specify folder  which satellite images should be downloaded')

parser.add_argument('--predownloaded_aerial', default=None, type=str, metavar='PREDOWNLOADED_AERIAL',
                    help='specify path of predownloaded Google Maps aerial images')

parser.add_argument('--latA', default=40.727983, type=float, metavar='LAT_A', help='latitude of point A')
parser.add_argument('--lonA', default=-4.0134441, type=float, metavar='LON_A', help='longitude of point A')
parser.add_argument('--latB', default=40.725659, type=float, metavar='LAT_B', help='latitude of point B')
parser.add_argument('--lonB', default=-4.0024875, type=float, metavar='LON_B', help='longitude of point B')
parser.add_argument('--test', action='store_true',
                    help='whether to test a TransGeo model on a particular file')
parser.add_argument('--image_path', default='.', type=str, metavar='IMAGE_PATH',
                    help='path to image file')
parser.add_argument('--input_panos', default='.', type=str, metavar='INPUT_PANOS',
                    help='path to panos')
parser.add_argument('--dataset_path', default='.', type=str, metavar='DATASET_PATH',
                    help='path to dataset')
parser.add_argument('--make_dataset', action='store_true',
                    help='whether to make a new dataset for TransGeo')

### END OF OUR ARGUMENTS ###

parser.add_argument('--world_size', default=-1, type=int,
                    help='number of nodes for distributed training')
parser.add_argument('--rank', default=-1, type=int,
                    help='node rank for distributed training')
parser.add_argument('--dist_url', default='tcp://224.66.41.62:23456', type=str,
                    help='url used to set up distributed training')
parser.add_argument('--dist_backend', default='nccl', type=str,
                    help='distributed backend')
parser.add_argument('--seed', default=None, type=int,
                    help='seed for initializing training. ')
parser.add_argument('--gpu', default=None, type=int,
                    help='GPU id to use.')
parser.add_argument('--multiprocessing_distributed', action='store_true',
                    help='Use multi-processing distributed training to launch '
                         'N processes per node, which has N GPUs. This is the '
                         'fastest way to use PyTorch for either single node or '
                         'multi node data parallel training')
parser.add_argument('-e', '--evaluate', action='store_true',
                    help='evaluate model on validation set')
parser.add_argument('--train', action='store_true',
                    help='train model on training set')
# moco specific configs:
parser.add_argument('--dim', default=1000, type=int,
                    help='feature dimension (default: 128)')

# options for moco v2
parser.add_argument('--cos', action='store_true',
                    help='use cosine lr schedule')

parser.add_argument('--cross', action='store_true',
                    help='use cross area')

parser.add_argument('--dataset', default='vigor', type=str,
                    help='vigor, cvusa, cvact')
parser.add_argument('--op', default='adam', type=str,
                    help='sgd, adam, adamw')

parser.add_argument('--share', action='store_true',
                    help='share fc')

parser.add_argument('--mining', action='store_true',
                    help='mining')
parser.add_argument('--asam', action='store_true',
                    help='asam')

parser.add_argument('--rho', default=0.05, type=float,
                    help='rho for sam')
parser.add_argument('--sat_res', default=0, type=int,
                    help='resolution for satellite')

parser.add_argument('--crop', action='store_true',
                    help='nonuniform crop')

parser.add_argument('--fov', default=0, type=int,
                    help='Fov')




best_acc1 = 0


def compute_complexity(model, args):
    if args.dataset == 'vigor':
        size_sat = [320, 320]  # [512, 512]
        size_sat_default = [320, 320]  # [512, 512]
        size_grd = [320, 640]
    elif args.dataset == 'cvusa':
        size_sat = [256, 256]  # [512, 512]
        size_sat_default = [256, 256]  # [512, 512]
        size_grd = [112, 616]  # [224, 1232]
    elif args.dataset == 'cvact':
        size_sat = [256, 256]  # [download_da
        print('flops:', (macs_1+macs_2)/1e9, 'params:', (params_1+params_2)/1e6)



def main():
    args = parser.parse_args()
    print(args)

    if args.seed is not None:
        random.seed(args.seed)
        torch.manual_seed(args.seed)
        cudnn.deterministic = True                

    if args.gpu is not None:
        warnings.warn('You have chosen a specific GPU. This will completely '
                      'disable data parallelism.')

    if args.dist_url == "env://" and args.world_size == -1:
        args.world_size = int(os.environ["WORLD_SIZE"])

    args.distributed = args.world_size > 1 or args.multiprocessing_distributed

    def print_pass(*args):
        pass
    builtins.print = print_pass

    ngpus_per_node = torch.cuda.device_count()
    if args.multiprocessing_distributed:
        # Since we have ngpus_per_node processes per node, the total world_size
        # needs to be adjusted accordingly
        args.world_size = ngpus_per_node * args.world_size
        # Use torch.multiprocessing.spawn to launch distributed processes: the
        # main_worker process function
        mp.spawn(main_worker, nprocs=ngpus_per_node, args=(ngpus_per_node, args))
    else:
        # Simply call main_worker function
        main_worker(args.gpu, ngpus_per_node, args)

def main_worker(gpu, ngpus_per_node, args):
    global best_acc1
    args.gpu = gpu
    args.ngpus_per_node = ngpus_per_node

    # suppress printing if not master
    if args.multiprocessing_distributed and args.gpu != 0:
        def print_pass(*args):
            pass
        builtins.print = print_pass

    if args.make_dataset == True:
        print("transgeo_mkdataset: starting...")

        if args.download_data:
            transgeo_mkdataset(args.input_panos,args.dataset,gmaps_downloaded=None,download_from_scratch=True,BASE_DIRECTORY=args.dataset_path)
        #else:
        #    transgeo_mkdataset_predownloaded(args.input_panos,args.dataset,gmaps_downloaded=None,download_from_scratch=False,BASE_DIRECTORY=args.dataset_path)

        print("transgeo_mkdataset: ending...")

    if args.train == True:
        print("invoking transgeo_train()")
        transgeo_train(args.gpu, args.ngpus_per_node, args)
        print("finishing transgeo_train()")
        return

    if args.gpu is not None:
        print("Use GPU: {} for training".format(args.gpu))

    if args.distributed:
        if args.dist_url == "env://" and args.rank == -1:
            args.rank = int(os.environ["RANK"])
        if args.multiprocessing_distributed:
            # For multiprocessing distributed training, rank needs to be the
            # global rank among all the processes
            args.rank = args.rank * ngpus_per_node + gpu
        dist.init_process_group(backend=args.dist_backend, init_method=args.dist_url,
                                world_size=args.world_size, rank=args.rank)
    # create model
    print("=> creating model '{}'")

    model = TransGeo(args=args)

    if args.distributed:
        # For multiprocessing distributed, DistributedDataParallel constructor
        # should always set the single device scope, otherwise,
        # DistributedDataParallel will use all available devices.
        if args.gpu is not None:
            torch.cuda.set_device(args.gpu)
            model.cuda(args.gpu)
            # When using a single GPU per process and per
            # DistributedDataParallel, we need to divide the batch size
            # ourselves based on the total number of GPUs we have
            args.batch_size = int(args.batch_size / ngpus_per_node)
            args.workers = int((args.workers + ngpus_per_node - 1) / ngpus_per_node)
            model = torch.nn.parallel.DistributedDataParallel(model, device_ids=[args.gpu])
        else:
            model.cuda()
            # Distrtransgeo_train(gpu, ngpus_per_node, args)ibutedDataParallel will divide and allocate batch_size to all
            # available GPUs if device_ids are not set
            model = torch.nn.parallel.DistributedDataParallel(model)
    elif args.gpu is not None:
        torch.cuda.set_device(args.gpu)
        model = model.cuda(args.gpu)
    else:
        # DataParallel will divide and allocate batch_size to all available GPUs
        model = torch.nn.DataParallel(model).cuda()

    parameters = list(filter(lambda p: p.requires_grad, model.parameters()))
    for name, param in model.named_parameters():
        if param.requires_grad:
            print(name)
    # compute_complexity(model, args)  # uncomment to see detailed computation cost
    criterion = SoftTripletBiLoss().cuda(args.gpu)

    if args.op == 'sgd':
        optimizer = torch.optim.SGD(model.parameters(), args.lr, momentum=args.momentum, weight_decay=args.weight_decay)
    elif args.op == 'adam':
        optimizer = torch.optim.Adam(parameters, args.lr, betas=(0.9, 0.999), eps=1e-08, weight_decay=args.weight_decay)
    elif args.op == 'adamw':
        optimizer = torch.optim.AdamW(parameters, args.lr, betas=(0.9, 0.999), eps=1e-08, weight_decay=args.weight_decay, amsgrad=False)
    elif args.op == 'sam':
        base_optimizer = torch.optim.AdamW
        optimizer = SAM(parameters, base_optimizer,  lr=args.lr, betas=(0.9, 0.999), eps=1e-08, weight_decay=args.weight_decay, amsgrad=False, rho=args.rho, adaptive=args.asam)

    # optionally resume from a checkpoint
    if args.resume:
        if os.path.isfile(args.resume):
            print("=> loading checkpoint '{}'".format(args.resume))
            if args.gpu is None:
                checkpoint = torch.load(args.resume)
            else:
                # Map model to be loaded to specified single gpu.
                loc = 'cuda:{}'.format(args.gpu)
                checkpoint = torch.load(args.resume, map_location=loc)
            if not args.crop:
                args.start_epoch = checkpoint['epoch']
            best_acc1 = checkpoint['best_acc1']
            if args.crop and args.sat_res != 0:
                pos_embed_reshape = checkpoint['state_dict']['module.reference_net.pos_embed'][:, 2:, :].reshape(
                    [1,
                     np.sqrt(checkpoint['state_dict']['module.reference_net.pos_embed'].shape[1] - 2).astype(int),
                     np.sqrt(checkpoint['state_dict']['module.reference_net.pos_embed'].shape[1] - 2).astype(int),
                     model.module.reference_net.embed_dim]).permute((0, 3, 1, 2))
                checkpoint['state_dict']['module.reference_net.pos_embed'] = \
                    torch.cat([checkpoint['state_dict']['module.reference_net.pos_embed'][:, :2, :],
                               torch.nn.functional.interpolate(pos_embed_reshape, (
                               args.sat_res // model.module.reference_net.patch_embed.patch_size[0],
                               args.sat_res // model.module.reference_net.patch_embed.patch_size[1]),
                                                               mode='bilinear').permute((0, 2, 3, 1)).reshape(
                                   [1, -1, model.module.reference_net.embed_dim])], dim=1)

            model.load_state_dict(checkpoint['state_dict'])
            if args.op == 'sam' and args.dataset != 'cvact':    # Loading the optimizer status gives better result on CVUSA, but not on CVACT.
                optimizer.load_state_dict(checkpoint['optimizer'])
            print("=> loaded checkpoint '{}' (epoch {})"
                  .format(args.resume, checkpoint['epoch']))
        else:
            print("=> no checkpoint found at '{}'".format(args.resume))

    cudnn.benchmark = True

    # Data loading code
    if not os.path.exists(args.save_path):
        os.mkdir(args.save_path)
        os.mkdir(os.path.join(args.save_path, 'attention'))
        os.mkdir(os.path.join(args.save_path, 'attention','train'))
        os.mkdir(os.path.join(args.save_path, 'attention','val'))

    if args.dataset == 'vigor':
        dataset = VIGOR
        mining_sampler = DistributedMiningSamplerVigor
    elif args.dataset == 'cvusa':
        dataset = CVUSA
        mining_sampler = DistributedMiningSampler
    elif args.dataset == 'cvact':
        dataset = CVACT
        mining_sampler = DistributedMiningSampler
    elif args.dataset == 'RoadSegment':
        dataset = RoadSegment
        mining_sampler = DistributedMiningSampler
    elif args.dataset == 'Navacerrada':
        dataset = Navacerrada
        mining_sampler = DistributedMiningSampler

    train_dataset = dataset(root=args.dataset_path,mode='train', print_bool=True, same_area=(not args.cross),args=args)
    train_scan_dataset = dataset(root=args.dataset_path,mode='scan_train' if args.dataset == 'vigor' else 'train', print_bool=True, same_area=(not args.cross), args=args)
    val_scan_dataset = dataset(root=args.dataset_path,mode='scan_val', same_area=(not args.cross), args=args)
    val_query_dataset = dataset(root=args.dataset_path,mode='test_query', same_area=(not args.cross), args=args)
    val_reference_dataset = dataset(root=args.dataset_path,mode='test_reference', same_area=(not args.cross), args=args)

    if args.distributed:
        if args.mining:
            train_sampler = mining_sampler(train_dataset, batch_size=args.batch_size, dim=args.dim, save_path=args.save_path)
            if args.resume:
                train_sampler.load(args.resume.replace(args.resume.split('/')[-1],''))
        else:
            train_sampler = torch.utils.data.distributed.DistributedSampler(train_dataset)
    else:
        train_sampler = None

    train_loader = torch.utils.data.DataLoader(
        train_dataset, batch_size=args.batch_size, shuffle=(train_sampler is None),
        num_workers=args.workers, pin_memory=True, sampler=train_sampler, drop_last=True)

    train_scan_loader = torch.utils.data.DataLoader(
        train_scan_dataset, batch_size=args.batch_size, shuffle=False,
        num_workers=args.workers, pin_memory=True, sampler=torch.utils.data.distributed.DistributedSampler(train_scan_dataset), drop_last=False)

    val_scan_loader = torch.utils.data.DataLoader(
        val_scan_dataset, batch_size=args.batch_size, shuffle=False,
        num_workers=args.workers, pin_memory=True,
        sampler=torch.utils.data.distributed.DistributedSampler(val_scan_dataset), drop_last=False)

    val_query_loader = torch.utils.data.DataLoader(
        val_query_dataset,batch_size=args.batch_size, shuffle=False,
        num_workers=args.workers, pin_memory=True) # 512, 64
    val_reference_loader = torch.utils.data.DataLoader(
        val_reference_dataset, batch_size=args.batch_size, shuffle=False,
        num_workers=args.workers, pin_memory=True) # 80, 128

    if args.test:
        if not args.multiprocessing_distributed or args.gpu == 0:
            print(transgeo_inference(args.image_path, args.dataset, args.dataset_path, args.resume, args.seed, args.gpu, 1, args, False))
        return

    if args.evaluate:
        if not args.multiprocessing_distributed or args.gpu == 0:
            validate(val_query_loader, val_reference_loader, model, args, train_dataset.get_test_sat_list())
        return

    for epoch in range(args.start_epoch, args.epochs):

        print('start epoch:{}, date:{}'.format(epoch, datetime.now()))
        if args.distributed:
            train_sampler.set_epoch(epoch)
            if args.mining:
                train_sampler.update_epoch()
        adjust_learning_rate(optimizer, epoch, args)

        # train for one epoch
        train(train_loader, model, criterion, optimizer, epoch, args, train_sampler)

        # evaluate on validation set
        if not args.multiprocessing_distributed or args.gpu == 0:
            acc1 = validate(val_query_loader, val_reference_loader, model, args, train_dataset.get_test_sat_list())
            # remember best acc@1 and save checkpoint
            is_best = acc1 > best_acc1
            best_acc1 = max(acc1, best_acc1)
        torch.distributed.barrier()

        if not args.multiprocessing_distributed or (args.multiprocessing_distributed
                                                    and args.rank % ngpus_per_node == 0):
            save_checkpoint({
                'epoch': epoch + 1,
                'state_dict': model.state_dict(),
                'best_acc1': best_acc1,
                'optimizer': optimizer.state_dict(),
            }, is_best, filename='checkpoint.pth.tar', args=args) # 'checkpoint_{:04d}.pth.tar'.format(epoch)

    if not args.crop:
        model.module.reference_net.save = os.path.join(args.save_path, 'attention', 'train')
        scan(train_scan_loader, model, args)
        model.module.reference_net.save = os.path.join(args.save_path, 'attention', 'val')
        scan(val_scan_loader, model, args)

def transgeo_downloadsatellite_from_rectangle(download_folder,latA,lonA,latB,lonB):
    def download_url(lat,lon,tag,download_folder):
        img_size = 640, 640
        url_ = "https://maps.googleapis.com/maps/api/staticmap?center=%.6f,%.6f&zoom=20&size=%dx%d&scale=2&key=AIzaSyB95w0w7b83HMnCghZleZfCzhNE9ie2g7c&maptype=satellite" % (lat,lon,img_size[0],img_size[1])
        
        context = ssl._create_unverified_context()
        req = urllib.request.urlopen(url_,context=context)
        
        with open("%s/img_%s_%.6f_%.6f.png" % (download_folder,tag,lat,lon),"wb") as fp:
            fp.write(req.read())

    step = 0.000495
    
    lat_iter=0
    for lat in list(np.linspace(latB,latA,math.floor(abs(latB-latA)/step))):
        lon_iter=0
        for lon in list(np.linspace(lonA,lonB,math.floor(abs(lonA-lonB)/step))):
            if os.path.exists("%s/img_%s_%.6f_%.6f.png"%(download_folder,'thermi',lat,lon)):
                continue
            else:
                print("downloading image...")
                download_url(lat,lon,'thermi',download_folder)
            lon_iter+=1
        lat_iter+=1

def transgeo_train(gpu, ngpus_per_node, args):

    global best_acc1
    args.gpu = gpu
    args.ngpus_per_node = ngpus_per_node

    # suppress printing if not master
    if args.multiprocessing_distributed and args.gpu != 0:
        def print_pass(*args):
            pass
        builtins.print = print_pass

    if args.gpu is not None:
        print("Use GPU: {} for training".format(args.gpu))

    if args.distributed:
        if args.dist_url == "env://" and args.rank == -1:
            args.rank = int(os.environ["RANK"])
        if args.multiprocessing_distributed:
            # For multiprocessing distributed training, rank needs to be the
            # global rank among all the processes
            args.rank = args.rank * ngpus_per_node + gpu
        dist.init_process_group(backend=args.dist_backend, init_method=args.dist_url,
                                world_size=args.world_size, rank=args.rank)
    # create model
    print("=> creating model '{}'")

    model = TransGeo(args=args)

    if args.distributed:
        # For multiprocessing distributed, DistributedDataParallel constructor
        # should always set the single device scope, otherwise,
        # DistributedDataParallel will use all available devices.
        if args.gpu is not None:
            torch.cuda.set_device(args.gpu)
            model.cuda(args.gpu)
            # When using a single GPU per process and per
            # DistributedDataParallel, we need to divide the batch size
            # ourselves based on the total number of GPUs we have
            args.batch_size = int(args.batch_size / ngpus_per_node)
            args.workers = int((args.workers + ngpus_per_node - 1) / ngpus_per_node)
            model = torch.nn.parallel.DistributedDataParallel(model, device_ids=[args.gpu])
        else:
            model.cuda()
            # Distrtransgeo_train(gpu, ngpus_per_node, args)ibutedDataParallel will divide and allocate batch_size to all
            # available GPUs if device_ids are not set
            model = torch.nn.parallel.DistributedDataParallel(model)
    elif args.gpu is not None:
        torch.cuda.set_device(args.gpu)
        model = model.cuda(args.gpu)
    else:
        # DataParallel will divide and allocate batch_size to all available GPUs
        model = torch.nn.DataParallel(model).cuda()

    parameters = list(filter(lambda p: p.requires_grad, model.parameters()))
    for name, param in model.named_parameters():
        if param.requires_grad:
            print(name)

    # compute_complexity(model, args)  # uncomment to see detailed computation cost
    criterion = SoftTripletBiLoss().cuda(args.gpu)

    if args.op == 'sgd':
        optimizer = torch.optim.SGD(model.parameters(), args.lr, momentum=args.momentum, weight_decay=args.weight_decay)
    elif args.op == 'adam':
        optimizer = torch.optim.Adam(parameters, args.lr, betas=(0.9, 0.999), eps=1e-08, weight_decay=args.weight_decay)
    elif args.op == 'adamw':
        optimizer = torch.optim.AdamW(parameters, args.lr, betas=(0.9, 0.999), eps=1e-08, weight_decay=args.weight_decay, amsgrad=False)
    elif args.op == 'sam':
        base_optimizer = torch.optim.AdamW
        optimizer = SAM(parameters, base_optimizer,  lr=args.lr, betas=(0.9, 0.999), eps=1e-08, weight_decay=args.weight_decay, amsgrad=False, rho=args.rho, adaptive=args.asam)

    # optionally resume from a checkpoint
    if args.resume:
        if os.path.isfile(args.resume):
            print("=> loading checkpoint '{}'".format(args.resume))
            if args.gpu is None:
                checkpoint = torch.load(args.resume)
            else:
                # Map model to be loaded to specified single gpu.
                loc = 'cuda:{}'.format(args.gpu)
                checkpoint = torch.load(args.resume, map_location=loc)
            if not args.crop:
                args.start_epoch = checkpoint['epoch']
            best_acc1 = checkpoint['best_acc1']
            if args.crop and args.sat_res != 0:
                pos_embed_reshape = checkpoint['state_dict']['module.reference_net.pos_embed'][:, 2:, :].reshape(
                    [1,
                     np.sqrt(checkpoint['state_dict']['module.reference_net.pos_embed'].shape[1] - 2).astype(int),
                     np.sqrt(checkpoint['state_dict']['module.reference_net.pos_embed'].shape[1] - 2).astype(int),
                     model.module.reference_net.embed_dim]).permute((0, 3, 1, 2))
                checkpoint['state_dict']['module.reference_net.pos_embed'] = \
                    torch.cat([checkpoint['state_dict']['module.reference_net.pos_embed'][:, :2, :],
                               torch.nn.functional.interpolate(pos_embed_reshape, (
                               args.sat_res // model.module.reference_net.patch_embed.patch_size[0],
                               args.sat_res // model.module.reference_net.patch_embed.patch_size[1]),
                                                               mode='bilinear').permute((0, 2, 3, 1)).reshape(
                                   [1, -1, model.module.reference_net.embed_dim])], dim=1)

            model.load_state_dict(checkpoint['state_dict'])
            if args.op == 'sam' and args.dataset != 'cvact':    # Loading the optimizer status gives better result on CVUSA, but not on CVACT.
                optimizer.load_state_dict(checkpoint['optimizer'])
            print("=> loaded checkpoint '{}' (epoch {})"
                  .format(args.resume, checkpoint['epoch']))
        else:
            print("=> no checkpoint found at '{}'".format(args.resume))

    cudnn.benchmark = True

    # Data loading code
    if not args.multiprocessing_distributed or args.gpu == 0:
        if not os.path.exists(args.save_path):
            os.mkdir(args.save_path)
            os.mkdir(os.path.join(args.save_path, 'attention'))
            os.mkdir(os.path.join(args.save_path, 'attention','train'))
            os.mkdir(os.path.join(args.save_path, 'attention','val'))

    if args.dataset == 'Navacerrada':
        dataset = Navacerrada
        mining_sampler = DistributedMiningSampler
    else:
        print("Different dataset from 'Navacerrada' passed in args.dataset. Please change this and run the script again.")
        return

    train_dataset = dataset(root=args.dataset_path, mode='train', print_bool=True, same_area=(not args.cross),args=args)
    train_scan_dataset = dataset(root=args.dataset_path, mode='scan_train' if args.dataset == 'vigor' else 'train', print_bool=True, same_area=(not args.cross), args=args)
    val_scan_dataset = dataset(root=args.dataset_path, mode='scan_val', same_area=(not args.cross), args=args)
    val_query_dataset = dataset(root=args.dataset_path, mode='test_query', same_area=(not args.cross), args=args)
    val_reference_dataset = dataset(root=args.dataset_path, mode='test_reference', same_area=(not args.cross), args=args)

    if args.distributed:
        if args.mining:
            train_sampler = mining_sampler(train_dataset, batch_size=args.batch_size, dim=args.dim, save_path=args.save_path)
            if args.resume:
                train_sampler.load(args.resume.replace(args.resume.split('/')[-1],''))
        else:
            train_sampler = torch.utils.data.distributed.DistributedSampler(train_dataset)
    else:
        train_sampler = None

    train_loader = torch.utils.data.DataLoader(
        train_dataset, batch_size=args.batch_size, shuffle=(train_sampler is None),
        num_workers=args.workers, pin_memory=True, sampler=train_sampler, drop_last=True)

    train_scan_loader = torch.utils.data.DataLoader(
        train_scan_dataset, batch_size=args.batch_size, shuffle=False,
        num_workers=args.workers, pin_memory=True, sampler=torch.utils.data.distributed.DistributedSampler(train_scan_dataset), drop_last=False)

    val_scan_loader = torch.utils.data.DataLoader(
        val_scan_dataset, batch_size=args.batch_size, shuffle=False,
        num_workers=args.workers, pin_memory=True,
        sampler=torch.utils.data.distributed.DistributedSampler(val_scan_dataset), drop_last=False)

    val_query_loader = torch.utils.data.DataLoader(
        val_query_dataset,batch_size=32, shuffle=False,
        num_workers=args.workers, pin_memory=True) # 512, 64
    val_reference_loader = torch.utils.data.DataLoader(
        val_reference_dataset, batch_size=64, shuffle=False,
        num_workers=args.workers, pin_memory=True) # 80, 128
        
    for epoch in range(args.start_epoch, args.epochs):

        print('start epoch:{}, date:{}'.format(epoch, datetime.now()))
        if args.distributed:
            train_sampler.set_epoch(epoch)
            if args.mining:
                args.resumein_sampler.update_epoch()
        adjust_learning_rate(optimizer, epoch, args)

        # train for one epoch
        train(train_loader, model, criterion, optimizer, epoch, args, train_sampler)

        # evaluate on validation set
        if not args.multiprocessing_distributed or args.gpu == 0:
            acc1 = validate(val_query_loader, val_reference_loader, model, args, train_dataset.get_test_sat_list())
            # remember best acc@1 and save checkpoint
            is_best = acc1 > best_acc1
            best_acc1 = max(acc1, best_acc1)
        torch.distributed.barrier()

        if not args.multiprocessing_distributed or (args.multiprocessing_distributed
                                                    and args.rank % ngpus_per_node == 0):
            save_checkpoint({
                'epoch': epoch + 1,
                'state_dict': model.state_dict(),
                'best_acc1': best_acc1,
                'optimizer': optimizer.state_dict(),
            }, is_best, filename='checkpoint.pth.tar', args=args) # 'checkpoint_{:04d}.pth.tar'.format(epoch)

#    train(train_loader, model, criterion, optimizer, epoch, args, train_sampler=None)
def transgeo_inference(image_path, dataset, dataset_path, checkpoint_path, seed, gpu, ngpus_per_node=1, args=None, verbose=False):
    if args==None:
        args = InferenceArgs(image_path, dataset, dataset_path, checkpoint_path, seed, gpu)

    if not os.path.exists(image_path):
        return None

    # remove trailing slash
    if dataset_path[-1] == '/':
        dataset_path[-1] = ''

    # now explode the directory structure
    parts = dataset_path.split('/')
    
    # get the last folder name
    dataset_name = parts[-1]

    # define configuration files and folders
    panoramicimage_configpath = os.path.join(dataset_path,'splits',dataset_name,'pano_label_balanced.txt')
    panoramicimage_dir = os.path.join(dataset_path,dataset_name,'panorama')

    satelliteimage_configpath = os.path.join(dataset_path,'splits',dataset_name,'satellite_list.txt')
    satelliteimage_dir = os.path.join(dataset_path,dataset_name,'satellite')
    
    splitsroot_dir = os.path.join(dataset_path,'splits',dataset_name)

    samearea_balanced_trainfile = os.path.join(splitsroot_dir,'same_area_balanced_train.txt')
    samearea_balanced_testfile = os.path.join(splitsroot_dir,'same_area_balanced_test.txt')

    # check if the previous files and folders do exist; otherwise, bail out.
    ret = None

    if not os.path.exists(panoramicimage_configpath):
        print("The path to pano_label_balanced.txt does not exist. Re-invoke function with a correct path: " + panoramicimage_configpath)
        return ret
    elif not os.path.exists(panoramicimage_dir):
        print("The path to panorama folder does not exist. Re-invoke function with a correct path: " + panoramicimage_dir)
        return ret
    elif not os.path.exists(satelliteimage_configpath):
        print("The path to satellite_list.txt does not exist. Re-invoke function with a correct path: " + satelliteimage_configpath)
        return ret
    elif not os.path.exists(splitsroot_dir):
        print("The path to the splits directory does not exist. Re-invoke function with a correct path: " + splitsroot_dir)
        return ret
    elif not os.path.exists(samearea_balanced_trainfile):
        print("The path to the same_area_balanced_train.txt file does not exist. Re-invoke function with a correct path: " + samearea_balanced_trainfile)
        return ret 
    elif not os.path.exists(samearea_balanced_testfile):
        print("The path to the same_area_balanced_test.txt file does not exist. Re-invoke function with a correct path: " + samearea_balanced_testfile)
        return ret
    
    # make backup copies of the configuration files
    shutil.copyfile(panoramicimage_configpath,panoramicimage_configpath+'.backup')
    shutil.copyfile(satelliteimage_configpath,satelliteimage_configpath+'.backup')
    shutil.copyfile(samearea_balanced_trainfile,samearea_balanced_trainfile+'.backup')
    shutil.copyfile(samearea_balanced_testfile,samearea_balanced_testfile+'.backup')

    if verbose:
        print("[Configuration]:\n" \
          "Panoramic image config file: %s\n" \
          "Panoramic image dir: %s\n" \
          "Satellite-image config: %s\n" \
          "Satellite-image dir: %s" % (panoramicimage_configpath,panoramicimage_dir,satelliteimage_configpath,satelliteimage_dir))
    
    # [1] copy requested input panoramic image into the panoramic images file
    try:
        shutil.copyfile(image_path, os.path.join(panoramicimage_dir,'IMG_query.jpg'))
    except OSError:
        print("Error copyfing query image 'IMG_query.jpg' to '%s/IMG_query.jpg'" % panoramicimage_dir)

    # spaghetti validate() contents; intentionally put here spaghetti-style so that we can
    # manupulate relevant retrieval results and associate them with GPS tags
    model = TransGeo(args=args)

    if args.distributed:
        # For multiprocessing distributed, DistributedDataParallel constructor
        # should always set the single device scope, otherwise,
        # DistributedDataParallel will use all available devices.
        if not dist.is_initialized():
            dist.init_process_group(backend=args.dist_backend, init_method=args.dist_url, world_size=args.world_size, rank=args.rank)
        
        if args.gpu is not None:
            torch.cuda.set_device(args.gpu)
            model.cuda(args.gpu)
            # When using a single GPU per process and per
            # DistributedDataParallel, we need to divide the batch size
            # ourselves based on the total number of GPUs we have
            args.batch_size = int(args.batch_size / ngpus_per_node)
            args.workers = int((args.workers + ngpus_per_node - 1) / ngpus_per_node)
            model = torch.nn.parallel.DistributedDataParallel(model, device_ids=[args.gpu])
        else:
            model.cuda()
            # DistributedDataParallel will divide and allocate batch_size to all
            # available GPUs if device_ids are not set
            model = torch.nn.parallel.DistributedDataParallel(model)
    elif args.gpu is not None:
        torch.cuda.set_device(args.gpu)
        model = model.cuda(args.gpu)
    else:
        # DataParallel will divide and allocate batch_size to all available GPUs
        model = torch.nn.DataParallel(model).cuda()

    parameters = list(filter(lambda p: p.requires_grad, model.parameters()))
    for name, param in model.named_parameters():
        if param.requires_grad:
            if verbose: print(name)

    # compute_complexity(model, args)  # uncomment to see detailed computation cost
    criterion = SoftTripletBiLoss().cuda(args.gpu)

    if args.op == 'sgd':
        optimizer = torch.optim.SGD(model.parameters(), args.lr, momentum=args.momentum, weight_decay=args.weight_decay)
    elif args.op == 'adam':
        optimizer = torch.optim.Adam(parameters, args.lr, betas=(0.9, 0.999), eps=1e-08, weight_decay=args.weight_decay)
    elif args.op == 'adamw':
        optimizer = torch.optim.AdamW(parameters, args.lr, betas=(0.9, 0.999), eps=1e-08, weight_decay=args.weight_decay, amsgrad=False)
    elif args.op == 'sam':
        base_optimizer = torch.optim.AdamW
        optimizer = SAM(parameters, base_optimizer,  lr=args.lr, betas=(0.9, 0.999), eps=1e-08, weight_decay=args.weight_decay, amsgrad=False, rho=args.rho, adaptive=args.asam)

    # optionally resume from a checkpoint
    if args.resume:
        if os.path.isfile(args.resume):
            if verbose: print("=> loading checkpoint '{}'".format(args.resume))
            if args.gpu is None:
                checkpoint = torch.load(args.resume)
            else:
                # Map model to be loaded to specified single gpu.
                loc = 'cuda:{}'.format(args.gpu)
                checkpoint = torch.load(args.resume, map_location=loc)
            if not args.crop:
                args.start_epoch = checkpoint['epoch']
            best_acc1 = checkpoint['best_acc1']
            if args.crop and args.sat_res != 0:
                pos_embed_reshape = checkpoint['state_dict']['module.reference_net.pos_embed'][:, 2:, :].reshape(
                    [1,
                     np.sqrt(checkpoint['state_dict']['module.reference_net.pos_embed'].shape[1] - 2).astype(int),
                     np.sqrt(checkpoint['state_dict']['module.reference_net.pos_embed'].shape[1] - 2).astype(int),
                     model.module.reference_net.embed_dim
                    ]).permute((0, 3, 1, 2))
                checkpoint['state_dict']['module.reference_net.pos_embed'] = \
                    torch.cat([checkpoint['state_dict']['module.reference_net.pos_embed'][:, :2, :],
                               torch.nn.functional.interpolate(pos_embed_reshape, (
                               args.sat_res // model.module.reference_net.patch_embed.patch_size[0],
                               args.sat_res // model.module.reference_net.patch_embed.patch_size[1]),
                                                               mode='bilinear').permute((0, 2, 3, 1)).reshape(
                                   [1, -1, model.module.reference_net.embed_dim])], dim=1)

            model.load_state_dict(checkpoint['state_dict'])
            if args.op == 'sam' and args.dataset != 'cvact':    # Loading the optimizer status gives better result on CVUSA, but not on CVACT.
                optimizer.load_state_dict(checkpoint['optimizer'])
            if verbose: print("=> loaded checkpoint '{}' (epoch {})"
                  .format(args.resume, checkpoint['epoch']))
        else:
            print("=> no checkpoint found at '{}'".format(args.resume))

    cudnn.benchmark = True

    # Data loading code
    if not args.multiprocessing_distributed or args.gpu == 0:
        if not os.path.exists(args.save_path):
            os.mkdir(args.save_path)
            os.mkdir(os.path.join(args.save_path, 'attention'))
            os.mkdir(os.path.join(args.save_path, 'attention','train'))
            os.mkdir(os.path.join(args.save_path, 'attention','val'))

    if args.dataset == 'vigor':
        dataset = VIGOR
        mining_sampler = DistributedMiningSamplerVigor
    elif args.dataset == 'cvusa':
        dataset = CVUSA
        mining_sampler = DistributedMiningSampler
    elif args.dataset == 'cvact':
        dataset = CVACT
        mining_sampler = DistributedMiningSampler
    elif args.dataset == 'RoadSegment':
        dataset = RoadSegment
        mining_sampler = DistributedMiningSampler
    elif args.dataset == 'Navacerrada':
        # find the nearest neighbor locations and associate the closest GPS tag
        fp_tr = open(samearea_balanced_trainfile+'.backup','r')
        fp_tr_lines = fp_tr.readlines()
        fp_tr_sat = fp_tr_lines[0].split(' ')[1]
        fp_tr.close()

        fp_query = open(samearea_balanced_testfile,'w+')
        fp_query.write('IMG_query.jpg %s 133.0 -133.0 %s -202.0 288.0 %s -133.0 -133.0 %s -133.0 133.0\n' % (fp_tr_sat,fp_tr_sat,fp_tr_sat,fp_tr_sat))
        fp_query.close()

        dataset = Navacerrada
        mining_sampler = DistributedMiningSampler

    train_dataset = dataset(root=args.dataset_path,mode='train', same_area=(not args.cross),args=args)
    train_scan_dataset = dataset(root=args.dataset_path,mode='scan_train' if args.dataset == 'vigor' else 'train', same_area=(not args.cross), args=args)
    val_scan_dataset = dataset(root=args.dataset_path,mode='scan_val', same_area=(not args.cross), args=args)
    val_query_dataset = dataset(root=args.dataset_path,mode='test_query', same_area=(not args.cross), args=args)
    val_reference_dataset = dataset(root=args.dataset_path,mode='test_reference', same_area=(not args.cross), args=args)

    if args.distributed:
        if args.mining:
            train_sampler = mining_sampler(train_dataset, batch_size=args.batch_size, dim=args.dim, save_path=args.save_path)
            if args.resume:
                train_sampler.load(args.resume.replace(args.resume.split('/')[-1],''))
        else:
            train_sampler = torch.utils.data.distributed.DistributedSampler(train_dataset)
    else:
        train_sampler = None

    train_loader = torch.utils.data.DataLoader(
        train_dataset, batch_size=args.batch_size, shuffle=(train_sampler is None),
        num_workers=args.workers, pin_memory=True, sampler=train_sampler, drop_last=True)

    train_scan_loader = torch.utils.data.DataLoader(
        train_scan_dataset, batch_size=args.batch_size, shuffle=False,
        num_workers=args.workers, pin_memory=True, sampler=torch.utils.data.distributed.DistributedSampler(train_scan_dataset), drop_last=False)

    val_scan_loader = torch.utils.data.DataLoader(
        val_scan_dataset, batch_size=args.batch_size, shuffle=False,
        num_workers=args.workers, pin_memory=True,
        sampler=torch.utils.data.distributed.DistributedSampler(val_scan_dataset), drop_last=False)

    val_query_loader = torch.utils.data.DataLoader(
        val_query_dataset,batch_size=32, shuffle=False,
        num_workers=args.workers, pin_memory=True) # 512, 64
    val_reference_loader = torch.utils.data.DataLoader(
        val_reference_dataset, batch_size=64, shuffle=False,
        num_workers=args.workers, pin_memory=True) # 80, 128
            
    model_query = model.module.query_net
    model_reference = model.module.reference_net
    
    if args.distributed:
        if args.gpu is not None:
            torch.cuda.set_device(args.gpu)
            
            model_query.cuda(args.gpu)
            model_reference.cuda(args.gpu)

    model_query.eval()
    model_reference.eval()

    query_features = np.zeros([len(val_query_loader.dataset), args.dim])
    query_labels = np.zeros([len(val_query_loader.dataset)])
    reference_features = np.zeros([len(val_reference_loader.dataset), args.dim])

    with torch.no_grad():
        #FIXME: accelerate training features computation by storing features computed previously
        if True: #not os.path.exists('features.npy'):
            for i, (images, indexes, atten) in enumerate(val_reference_loader):
                if args.gpu is not None:
                    images = images.cuda(args.gpu, non_blocking=True)
                    indexes = indexes.cuda(args.gpu, non_blocking=True)

                # compute output
                if args.crop:
                    reference_embed = model_reference(x=images, atten=atten)
                else:
                    reference_embed = model_reference(x=images, indexes=indexes)  # delta

                reference_features[indexes.cpu().numpy().astype(int), :] = reference_embed.detach().cpu().numpy()
            np.save('features.npy', reference_features)
        else:
            reference_features = np.load('features.npy')

        # query features
        for i, (images, indexes, labels) in enumerate(val_query_loader):
            if args.gpu is not None:
                images = images.cuda(args.gpu, non_blocking=True)
                indexes = indexes.cuda(args.gpu, non_blocking=True)
                labels = labels.cuda(args.gpu, non_blocking=True)

            # compute output
            query_embed = model_query(images)

            query_features[indexes.cpu().numpy(), :] = query_embed.cpu().numpy()
            query_labels[indexes.cpu().numpy()] = labels.cpu().numpy()
    
    gps_tags = []

    fp = open(satelliteimage_configpath,'r')
    for line in fp.readlines():
        line = line.replace('\n','')
        imgtoks = line.split('_')
        imglat = float(imgtoks[2])
        imglon = float(imgtoks[3].replace('.png',''))
        gps_tags.append((imglat,imglon))
    fp.close()
    
    # compute the cosine similarity matrix
    N = query_features.shape[0]
    M = reference_features.shape[0]
    
    query_features_norm = np.sqrt(np.sum(query_features**2, axis=1, keepdims=True))
    reference_features_norm = np.sqrt(np.sum(reference_features ** 2, axis=1, keepdims=True))

    similarity = np.matmul(query_features/query_features_norm, (reference_features/reference_features_norm).transpose())

    # find the best aerial-image match
    max_sim_val = similarity[0,0]
    max_sim_idx = 0

    #print(N)
    #print(M)

    #print(query_features.shape)
    #print(reference_features.shape)
    #print(similarity.shape)
    #print(len(gps_tags))

    for j in range(M):
        if similarity[0,j] > max_sim_val:
            max_sim_val = similarity[0,j]
            max_sim_idx = j

    # rolling back older configuration files and rolling back data storage
    shutil.copyfile(panoramicimage_configpath+'.backup',panoramicimage_configpath)
    shutil.copyfile(satelliteimage_configpath+'.backup',satelliteimage_configpath)
    shutil.copyfile(samearea_balanced_trainfile+'.backup',samearea_balanced_trainfile)
    shutil.copyfile(samearea_balanced_testfile+'.backup',samearea_balanced_testfile)

    os.remove(panoramicimage_configpath+'.backup')
    os.remove(satelliteimage_configpath+'.backup')
    os.remove(samearea_balanced_trainfile+'.backup')
    os.remove(samearea_balanced_testfile+'.backup')
    
    os.remove(os.path.join(panoramicimage_dir,'IMG_query.jpg'))

    return gps_tags[max_sim_idx][0], gps_tags[max_sim_idx][1]
    #return gps_tags[max_sim_idx]

def transgeo_mkdataset(input_panos, dataset_name, gmaps_downloaded=None, download_from_scratch=True, BASE_DIRECTORY=None):
    if input_panos[-1] == '/':
        input_panos[-1] = ''
        
    if BASE_DIRECTORY == None:
        dataset_basedir = os.path.join(os.getcwd())
    else:
        dataset_basedir = os.path.join(BASE_DIRECTORY)

    os.makedirs(dataset_basedir, exist_ok=True)

    dataset_imgbasedir = os.path.join(dataset_basedir,dataset_name)
    os.makedirs(dataset_imgbasedir, exist_ok=True)

    dataset_splitsdir = os.path.join(dataset_basedir,'splits',dataset_name)
    os.makedirs(dataset_splitsdir, exist_ok=True)

    panorama_basedir = os.path.join(dataset_imgbasedir,'panorama')
    os.makedirs(panorama_basedir, exist_ok=True)
        
    satellite_basedir = os.path.join(dataset_imgbasedir,'satellite')
    os.makedirs(satellite_basedir, exist_ok=True)

    panorama_refbasedir = ''.join(dataset_basedir.split('/')[0:-1])

    # copy panoramic images from 'input_panos'
    gps_tags_fp_ = open('/tmp/gps_tags.txt','w')

    try:
        from GPSPhoto import gpsphoto

        for input_pano in os.listdir(input_panos):
            data = gpsphoto.getGPSData(os.path.join(input_panos,input_pano))

            lat_ = data['Latitude']
            lon_= data['Longitude']

            newfile_str_ = 'IMG_%.6f_%.6f.jpg' % (lat_,lon_)
                
            shutil.copyfile(os.path.join(input_panos,input_pano),os.path.join(panorama_basedir,newfile_str_))

            gps_tags_fp_.write('%.6f %.6f\n' % (lat_,lon_))
    except KeyError:
        print("File '%s' in '%s' does not have a GPS tag. Dataset generation cannot proceed without the files in that folder having GPS tags." % (input_pano,input_panos))
        return False
    except OSError:
        print("Copying file '%s' to '%s' cannot proceed." % (input_pano, os.path.join(panorama_basedir,newfile_str_)))
        return False

    gps_tags_fp_.close()

    # download satellite images
    from gmaps_bot import download_images
            
    path_to_coord_file = '/tmp/gps_tags.txt'

    # copy files from there to here
    #if download_from_scratch == False and gmaps_downloaded != None:
    #    for filed in os.listdir(gmaps_downloaded):
    #        shutil.copyfile(os.path.join(gmaps_downloaded,filed),os.path.join(satellite_basedir,filed))
    #else:
        
    aerialimage_filenames = download_images(path_to_coord_file,panorama_basedir,satellite_basedir,dataset_splitsdir,dataset_name,WRITE_TRAIN_DATA=True,ALLOW_DOWNLOAD=download_from_scratch,ALLOW_LOGGING=True)
        
    os.remove(path_to_coord_file)

    return True


def transgeo_mkdataset_predownloaded(input_panos, dataset_name, gmaps_downloaded=None, download_from_scratch=True, BASE_DIRECTORY=None):
    if input_panos[-1] == '/':
        input_panos[-1] = ''
        
    if BASE_DIRECTORY == None:
        dataset_basedir = os.path.join(os.getcwd())
    else:
        dataset_basedir = os.path.join(BASE_DIRECTORY)

    os.makedirs(dataset_basedir, exist_ok=True)

    dataset_imgbasedir = os.path.join(dataset_basedir,dataset_name)
    os.makedirs(dataset_imgbasedir, exist_ok=True)

    dataset_splitsdir = os.path.join(dataset_basedir,'splits',dataset_name)
    os.makedirs(dataset_splitsdir, exist_ok=True)

    panorama_basedir = os.path.join(dataset_imgbasedir,'panorama')
    os.makedirs(panorama_basedir, exist_ok=True)
        
    satellite_basedir = os.path.join(dataset_imgbasedir,'satellite')
    os.makedirs(satellite_basedir, exist_ok=True)

    panorama_refbasedir = ''.join(dataset_basedir.split('/')[0:-1])

    # copy panoramic images from 'input_panos'
    gps_tags_fp_ = open('/tmp/gps_tags.txt','w')

    try:
        from GPSPhoto import gpsphoto

        for input_pano in os.listdir(input_panos):
            data = gpsphoto.getGPSData(os.path.join(input_panos,input_pano))

            lat_ = data['Latitude']
            lon_= data['Longitude']

            newfile_str_ = 'IMG_%.6f_%.6f.jpg' % (lat_,lon_)
                
            shutil.copyfile(os.path.join(input_panos,input_pano),os.path.join(panorama_basedir,newfile_str_))

            gps_tags_fp_.write('%.6f %.6f\n' % (lat_,lon_))
    except KeyError:
        print("File '%s' in '%s' does not have a GPS tag. Dataset generation cannot proceed without the files in that folder having GPS tags." % (input_pano,input_panos))
        return False
    except OSError:
        print("Copying file '%s' to '%s' cannot proceed." % (input_pano, os.path.join(panorama_basedir,newfile_str_)))
        return False

    gps_tags_fp_.close()

    # download satellite images
    from gmaps_bot import download_images
            
    path_to_coord_file = '/tmp/gps_tags.txt'

    # copy files from there to here
    #if download_from_scratch == False and gmaps_downloaded != None:
    #    for filed in os.listdir(gmaps_downloaded):
    #        shutil.copyfile(os.path.join(gmaps_downloaded,filed),os.path.join(satellite_basedir,filed))
    #else:
        
    aerialimage_filenames = download_images(path_to_coord_file,panorama_basedir,satellite_basedir,dataset_splitsdir,dataset_name,WRITE_TRAIN_DATA=True,ALLOW_DOWNLOAD=download_from_scratch,ALLOW_LOGGING=True)
        
    os.remove(path_to_coord_file)

    return True

def train(train_loader, model, criterion, optimizer, epoch, args, train_sampler=None):
    batch_time = AverageMeter('Time', ':6.3f')
    data_time = AverageMeter('Data', ':6.3f')
    losses = AverageMeter('Loss', ':.4e')
    mean_ps = AverageMeter('Mean-P', ':6.2f')
    mean_ns = AverageMeter('Mean-N', ':6.2f')
    progress = ProgressMeter(
        len(train_loader),
        [batch_time, data_time, losses, mean_ps, mean_ns],
        prefix="Epoch: [{}]".format(epoch))

    # switch to train mode
    model.train()

    end = time.time()
    for i, (images_q, images_k, indexes, _, delta, atten) in enumerate(train_loader):

        # measure data loading time
        data_time.update(time.time() - end)

        if args.gpu is not None:
            images_q = images_q.cuda(args.gpu, non_blocking=True)
            images_k = images_k.cuda(args.gpu, non_blocking=True)
            indexes = indexes.cuda(args.gpu, non_blocking=True)

        # compute output
        if args.crop:
            embed_q, embed_k = model(im_q=images_q, im_k=images_k, delta=delta, atten=atten)
        else:
            embed_q, embed_k = model(im_q =images_q, im_k=images_k, delta=delta)

        loss, mean_p, mean_n = criterion(embed_q, embed_k)

        if args.mining:
            train_sampler.update(concat_all_gather(embed_k).detach().cpu().numpy(),concat_all_gather(embed_q).detach().cpu().numpy(),concat_all_gather(indexes).detach().cpu().numpy())
        losses.update(loss.item(), images_q.size(0))
        mean_ps.update(mean_p, images_q.size(0))
        mean_ns.update(mean_n, images_q.size(0))

        # compute gradient and do SGD step
        optimizer.zero_grad()
        loss.backward()
        if args.op != 'sam':
            optimizer.step()
        else:
            optimizer.first_step(zero_grad=True)

            # second forward-backward pass, only for ASAM
            if args.crop:
                embed_q, embed_k = model(im_q=images_q, im_k=images_k, delta=delta, atten=atten)
            else:
                embed_q, embed_k = model(im_q=images_q, im_k=images_k, delta=delta)

            loss, mean_p, mean_n = criterion(embed_q, embed_k)
            loss.backward()
            optimizer.second_step(zero_grad=True)

        # measure elapsed time
        batch_time.update(time.time() - end)
        end = time.time()

        if i % args.print_freq == 0:
            progress.display(i)

        del loss
        del embed_q
        del embed_k


# save all the attention map
def scan(loader, model, args):
    batch_time = AverageMeter('Time', ':6.3f')
    data_time = AverageMeter('Data', ':6.3f')
    progress = ProgressMeter(
        len(loader),
        [batch_time, data_time],
        prefix="Scan:")

    # switch to eval mode
    model.eval()

    with torch.no_grad():
        end = time.time()
        for i, (images_q, images_k, _, indexes , delta, _) in enumerate(loader):

            # measure data loading time
            data_time.update(time.time() - end)

            if args.gpu is not None:
                images_q = images_q.cuda(args.gpu, non_blocking=True)
                images_k = images_k.cuda(args.gpu, non_blocking=True)
                indexes = indexes.cuda(args.gpu, non_blocking=True)

            # compute output
            embed_q, embed_k = model(im_q =images_q, im_k=images_k, delta=delta, indexes=indexes)

            batch_time.update(time.time() - end)
            end = time.time()

            if i % args.print_freq == 0:
                progress.display(i)


# query features and reference features should be computed separately without correspondence label
def validate(val_query_loader, val_reference_loader, model, args, test_sat_list):
    batch_time = AverageMeter('Time', ':6.3f')
    progress_q = ProgressMeter(
        len(val_query_loader),
        [batch_time],
        prefix='Test_query: ')
    progress_k = ProgressMeter(
        len(val_reference_loader),
        [batch_time],
        prefix='Test_reference: ')

    # switch to evaluate mode
    model_query = model.module.query_net
    model_reference = model.module.reference_net
    if args.distributed:
        # For multiprocessing distributed, DistributedDataParallel constructor
        # should always set the single device scope, otherwise,
        # DistributedDataParallel will use all available devices.
        if args.gpu is not None:
            torch.cuda.set_device(args.gpu)
            model_query.cuda(args.gpu)
            model_reference.cuda(args.gpu)

    model_query.eval()
    model_reference.eval()
    print('model validate on cuda', args.gpu)

    query_features = np.zeros([len(val_query_loader.dataset), args.dim])
    query_labels = np.zeros([len(val_query_loader.dataset)])
    reference_features = np.zeros([len(val_reference_loader.dataset), args.dim])

    with torch.no_grad():
        end = time.time()

        # reference features
        if not os.path.exists('reference_features.npy'):
            for i, (images, indexes, atten) in enumerate(val_reference_loader):
                if args.gpu is not None:
                    images = images.cuda(args.gpu, non_blocking=True)
                    indexes = indexes.cuda(args.gpu, non_blocking=True)

                # compute output
                if args.crop:
                    reference_embed = model_reference(x=images, atten=atten)
                else:
                    reference_embed = model_reference(x=images, indexes=indexes)  # delta

                reference_features[indexes.cpu().numpy().astype(int), :] = reference_embed.detach().cpu().numpy()

                # measure elapsed time
                batch_time.update(time.time() - end)
                end = time.time()

                if i % args.print_freq == 0:
                    progress_k.display(i)

            end = time.time()

            np.save('reference_features.npy', reference_features)
        else:
            reference_features = np.load('reference_features.npy')

        # query features
        for i, (images, indexes, labels) in enumerate(val_query_loader):
            if args.gpu is not None:
                images = images.cuda(args.gpu, non_blocking=True)
                indexes = indexes.cuda(args.gpu, non_blocking=True)
                labels = labels.cuda(args.gpu, non_blocking=True)

            # compute output
            query_embed = model_query(images)

            query_features[indexes.cpu().numpy(), :] = query_embed.cpu().numpy()
            query_labels[indexes.cpu().numpy()] = labels.cpu().numpy()

            # measure elapsed time
            batch_time.update(time.time() - end)
            end = time.time()

            if i % args.print_freq == 0:
                progress_q.display(i)

        [top1, top5] = accuracy(query_features, reference_features, query_labels.astype(int), test_sat_list, args)

    if args.evaluate:
        np.save(os.path.join(args.save_path, 'grd_global_descriptor.npy'), query_features)
        np.save('sat_global_descriptor.npy', reference_features)

    return top1


def save_checkpoint(state, is_best, filename='checkpoint.pth.tar', args=None):
    torch.save(state, os.path.join(args.save_path,filename))
    if is_best:
        shutil.copyfile(os.path.join(args.save_path,filename), os.path.join(args.save_path,'model_best.pth.tar'))


class AverageMeter(object):
    """Computes and stores the average and current value"""
    def __init__(self, name, fmt=':f'):
        self.name = name
        self.fmt = fmt
        self.reset()

    def reset(self):
        self.val = 0
        self.avg = 0
        self.sum = 0
        self.count = 0

    def update(self, val, n=1):
        self.val = val
        self.sum += val * n
        self.count += n
        self.avg = self.sum / self.count

    def __str__(self):
        fmtstr = '{name} {val' + self.fmt + '} ({avg' + self.fmt + '})'
        return fmtstr.format(**self.__dict__)


class ProgressMeter(object):
    def __init__(self, num_batches, meters, prefix=""):
        self.batch_fmtstr = self._get_batch_fmtstr(num_batches)
        self.meters = meters
        self.prefix = prefix

    def display(self, batch):
        entries = [self.prefix + self.batch_fmtstr.format(batch)]
        entries += [str(meter) for meter in self.meters]
        print('\t'.join(entries))

    def _get_batch_fmtstr(self, num_batches):
        num_digits = len(str(num_batches // 1))
        fmt = '{:' + str(num_digits) + 'd}'
        return '[' + fmt + '/' + fmt.format(num_batches) + ']'


def adjust_learning_rate(optimizer, epoch, args):
    """Decay the learning rate based on schedule"""
    lr = args.lr
    if args.cos:  # cosine lr schedule
        lr *= 0.5 * (1. + math.cos(math.pi * epoch / args.epochs))
    else:  # stepwise lr schedule
        for milestone in args.schedule:
            lr *= 0.1 if epoch >= milestone else 1.
    for param_group in optimizer.param_groups:
        param_group['lr'] = lr

def accuracy(query_features, reference_features, query_labels, test_sat_list, args, topk=[1,5,10,20]):
    """Computes the accuracy over the k top predictions for the specified values of k"""
    ts = time.time()
    
    N = query_features.shape[0]
    M = reference_features.shape[0]
    
    topk.append(M//100)

    results = np.zeros([len(topk)])
    
    # for CVUSA, CVACT
    if N < 80000:
        query_features_norm = np.sqrt(np.sum(query_features**2, axis=1, keepdims=True))
        reference_features_norm = np.sqrt(np.sum(reference_features ** 2, axis=1, keepdims=True))
        similarity = np.matmul(query_features/query_features_norm, (reference_features/reference_features_norm).transpose())

        for i in range(N):
            try:
                ranking = np.sum((similarity[i,:]>similarity[i,query_labels[i]])*1.)
            except:
                pass   

            for j, k in enumerate(topk):
                if ranking < k:
                    results[j] += 1.

    else:
        # split the queries if the matrix is too large, e.g. VIGOR
        assert N % 4 == 0
        N_4 = N // 4
        for split in range(4):
            query_features_i = query_features[(split*N_4):((split+1)*N_4), :]
            query_labels_i = query_labels[(split*N_4):((split+1)*N_4)]
            query_features_norm = np.sqrt(np.sum(query_features_i ** 2, axis=1, keepdims=True))
            reference_features_norm = np.sqrt(np.sum(reference_features ** 2, axis=1, keepdims=True))
            similarity = np.matmul(query_features_i / query_features_norm, (reference_features / reference_features_norm).transpose())

            for i in range(query_features_i.shape[0]):
                # compute the ranking of the current test set index
                ranking = np.sum((similarity[i, :] > similarity[i, query_labels_i[i]])*1.)
                for j, k in enumerate(topk):
                    if ranking < k:
                        results[j] += 1.

    results = results/ query_features.shape[0] * 100.
    print('Percentage-top1:{}, top5:{}, top10:{}, top20:{}, top1%:{}, time:{}'.format(results[0], results[1], results[2], results[3], results[-1], time.time() - ts))
    return results[:2]



# utils
@torch.no_grad()
def concat_all_gather(tensor):
    """
    Performs all_gather operation on the provided tensors.
    *** Warning ***: torch.distributed.all_gather has no gradient.
    """
    tensors_gather = [torch.ones_like(tensor)
        for _ in range(torch.distributed.get_world_size())]
    torch.distributed.all_gather(tensors_gather, tensor, async_op=False)

    output = torch.cat(tensors_gather, dim=0)
    return output


if __name__ == '__main__':
    main()
