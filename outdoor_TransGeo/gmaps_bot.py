from math import cos, radians

from coordinate_conversion import get_pixel
from gps2distance import gps2distance

import urllib.request
import urllib.error
import argparse
import shutil
import urllib
import os.path
import random
import math
import ssl
import sys
import numpy as np

VERBOSE = True

parser = argparse.ArgumentParser(description='PyTorch ImageNet Training')

parser.add_argument('--predownload_path', default='./aerialmap_predownload', type=str, metavar='PREDOWNLOAD_PATH',
                    help='specify folder  which satellite images should be predownloaded')

parser.add_argument('--latA', default=40.810826, type=float, metavar='LAT_A', help='latitude of point A')
parser.add_argument('--lonA', default=-4.114784, type=float, metavar='LON_A', help='longitude of point A')
parser.add_argument('--latB', default=40.655108, type=float, metavar='LAT_B', help='latitude of point B')
parser.add_argument('--lonB', default=-3.844858, type=float, metavar='LON_B', help='longitude of point B')


def download_url(lat,lon,tag,folder):
    img_size = 320, 320
    url_ = "https://maps.googleapis.com/maps/api/staticmap?center=%.6f,%.6f&zoom=20&size=%dx%d&scale=2&key=AIzaSyB95w0w7b83HMnCghZleZfCzhNE9ie2g7c&maptype=satellite" % (lat,lon,img_size[0],img_size[1])

    try:
        context = ssl._create_unverified_context()
        req = urllib.request.urlopen(url_,context=context)
    
        with open("%s/img_%s_%.6f_%.6f.png" % (folder,tag,lat,lon),"wb") as fp:
            fp.write(req.read())
    except urllib.error.URLError:
        if VERBOSE: print("Exception caught in download_url() routine.")
        sys.exit(1)

def meters_to_lat_lon_displacement(m, origin_latitude):
    lat = m/111111
    lon = m/(111111 * cos(radians(origin_latitude)))
    return (lat, lon)

def download_images(path_to_centercoord_file, path_to_panoramadir, path_to_satellitedir, path_to_splitsroot, dataset_name, WRITE_TRAIN_DATA=False,ALLOW_DOWNLOAD=True, ALLOW_LOGGING=True):
    
    if VERBOSE:print("download_images: START")

    aerialimage_filenames = []

    with open(path_to_centercoord_file,'r') as fp:
        
        satellite_list = open(os.path.join(path_to_splitsroot,'satellite_list.txt'),'w+')
        same_area_balanced_train = open(os.path.join(path_to_splitsroot,'same_area_balanced_train.txt'),'w+')
        same_area_balanced_test = open(os.path.join(path_to_splitsroot,'same_area_balanced_test.txt'),'w+')
        pano_label_balanced = open(os.path.join(path_to_splitsroot,'pano_label_balanced.txt'),'w+')

        for line in fp.readlines():
            line = line.replace('\n','')
            
            parts = line.split(' ')

            lat_orig = float(parts[0])
            lon_orig = float(parts[1])
    
            lat, lon = meters_to_lat_lon_displacement(float(30.0),float(lat_orig))
            
            # center
            if ALLOW_DOWNLOAD == True:
                if VERBOSE:print("CENTER")
                if VERBOSE:print("%.6f %.6f" % (lat_orig,lon_orig))
            
            if ALLOW_DOWNLOAD == True:
                download_url(lat_orig,lon_orig,"CE",path_to_satellitedir)
            
            # top right
            lat_TR = lat_orig + lat
            lon_TR = lon_orig + lon

            lat_TR_x, lon_TR_y = get_pixel(lat_orig,lon_orig,lat_TR,lon_TR,20)
            
            lat_TR_tometer = (111000/abs(lat))*0.01
            lon_TR_tometer = (111000/abs(lon))*0.01

            lat_TR_pixels = math.ceil(lat_TR_tometer / 300.0)
            lon_TR_pixels = math.ceil(lon_TR_tometer / 300.0)
            
            # top left
            lat_TL = lat_orig + lat
            lon_TL = lon_orig - lon

            lat_TL_tometer = (111000/abs(lat))*0.01
            lon_TL_tometer = (111000/abs(lon))*0.01

            lat_TL_pixels = math.ceil(lat_TL_tometer / 300.0)
            lon_TL_pixels = math.ceil(lon_TL_tometer / 300.0)

            lat_TL_x, lon_TL_y = 133, 133 #get_pixel(lat_orig,lon_orig,lat_TL,lon_TL,20)

            # bottom right
            lat_BR = lat_orig - lat
            lon_BR = lon_orig + lon

            lat_BR_tometer = (111000/abs(lat))*0.01
            lon_BR_tometer = (111000/abs(lon))*0.01

            lat_BR_pixels = math.ceil(lat_BR_tometer / 300.0)
            lon_BR_pixels = math.ceil(lon_BR_tometer / 300.0)

            lat_BR_x, lon_BR_y = 133, 133 #get_pixel(lat_orig,lon_orig,lat_BR,lon_BR,20)

            # bottom left
            lat_BL = lat_orig - lat
            lon_BL = lon_orig - lon

            lat_BL_tometer = (111000/abs(lat))*0.01
            lon_BL_tometer = (111000/abs(lon))*0.01

            lat_BL_pixels = math.ceil(lat_BL_tometer / 300.0)
            lon_BL_pixels = math.ceil(lon_BL_tometer / 300.0)

            lat_BL_x, lon_BL_y = 133, 133 #get_pixel(lat_orig,lon_orig,lat_BL,lon_BL,20)

            if ALLOW_DOWNLOAD == True:
                if VERBOSE:print("TR")
                if VERBOSE:print("%.6f %.6f" % (lat_TR,lon_TR))
            if ALLOW_DOWNLOAD == True:
                download_url(lat_TR,lon_TR,"TR",path_to_satellitedir)

            if ALLOW_DOWNLOAD == True:
                if VERBOSE:print("TL")
                if VERBOSE:print("%.6f %.6f" % (lat_TL,lon_TL))
            if ALLOW_DOWNLOAD == True:
                download_url(lat_TL,lon_TL,"TL",path_to_satellitedir)

            if ALLOW_DOWNLOAD == True:
                if VERBOSE:print("BR")
                if VERBOSE:print("%.6f %.6f" % (lat_BR,lon_BR))
            if ALLOW_DOWNLOAD == True:
                download_url(lat_BR,lon_BR,"BR",path_to_satellitedir)

            if ALLOW_DOWNLOAD == True:
                if VERBOSE:print("BL")
                if VERBOSE:print("%.6f %.6f" % (lat_BL,lon_BL))
            if ALLOW_DOWNLOAD == True:
                download_url(lat_BL,lon_BL,"BL",path_to_satellitedir)
            
            satellite_list.write("img_TL_%.6f_%.6f.png\n" % (lat_TL,lon_TL))
            satellite_list.write("img_TR_%.6f_%.6f.png\n" % (lat_TR,lon_TR))
            satellite_list.write("img_BL_%.6f_%.6f.png\n" % (lat_BL,lon_BL))
            satellite_list.write("img_BR_%.6f_%.6f.png\n" % (lat_BR,lon_BR))

            aerialimage_filenames.append("img_TL_%.6f_%.6f.png" % (lat_TL,lon_TL))
            aerialimage_filenames.append("img_TR_%.6f_%.6f.png" % (lat_TR,lon_TR))
            aerialimage_filenames.append("img_BL_%.6f_%.6f.png" % (lat_BL,lon_BL))
            aerialimage_filenames.append("img_BR_%.6f_%.6f.png" % (lat_BR,lon_BR))

            pano_label_balanced.write("IMG_%.6f_%.6f.jpg img_TL_%.6f_%.6f.png %.1f %.1f img_TR_%.6f_%.6f.png %.1f %.1f img_BL_%.6f_%.6f.png %.1f %.1f img_BR_%.6f_%.6f.png %.1f %.1f\n" % \
                (lat_orig, \
                lon_orig, \
                lat_TL, \
                lon_TL, \
                lat_TL_x, \
                -lon_TL_y, \
                lat_TR, \
                lon_TR, \
                lat_TR_x, \
                lon_TR_y, \
                lat_BL, \
                lon_BL, \
                -lat_BL_x, \
                -lon_BL_y, \
                lat_BR, \
                lon_BR, \
                -lat_BR_x, \
                lon_BR_y))
                
            same_area_balanced_test.write("IMG_%.6f_%.6f.jpg img_TL_%.6f_%.6f.png %.1f %.1f img_TR_%.6f_%.6f.png %.1f %.1f img_BL_%.6f_%.6f.png %.1f %.1f img_BR_%.6f_%.6f.png %.1f %.1f\n" % \
                 (lat_orig, \
                  lon_orig, \
                    lat_TL, \
                    lon_TL, \
                    lat_TL_x, \
                    -lon_TL_y, \
                    lat_TR, \
                    lon_TR, \
                    lat_TR_x, \
                    lon_TR_y, \
                    lat_BL, \
                    lon_BL, \
                    -lat_BL_x, \
                    -lon_BL_y, \
                    lat_BR, \
                    lon_BR, \
                    -lat_BR_x, \
                    lon_BR_y))

            same_area_balanced_train.write("IMG_%.6f_%.6f.jpg img_TL_%.6f_%.6f.png %.1f %.1f img_TR_%.6f_%.6f.png %.1f %.1f img_BL_%.6f_%.6f.png %.1f %.1f img_BR_%.6f_%.6f.png %.1f %.1f\n" % \
                 (lat_orig, \
                  lon_orig, \
                    lat_TL, \
                    lon_TL, \
                    lat_TL_x, \
                    -lon_TL_y, \
                    lat_TR, \
                    lon_TR, \
                    lat_TR_x, \
                    lon_TR_y, \
                    lat_BL, \
                    lon_BL, \
                    -lat_BL_x, \
                    -lon_BL_y, \
                    lat_BR, \
                    lon_BR, \
                    -lat_BR_x, \
                    lon_BR_y))

        satellite_list.close()
        same_area_balanced_train.close()
        same_area_balanced_test.close()
        pano_label_balanced.close()

    if VERBOSE:print("download_images: END")

    return aerialimage_filenames

def transgeo_downloadsatellite_from_rectangle(download_folder,latA,lonA,latB,lonB):
    def download_url(lat,lon,tag,download_folder):
        img_size = 640, 640
        url_ = "https://maps.googleapis.com/maps/api/staticmap?center=%.6f,%.6f&zoom=20&size=%dx%d&scale=2&key=AIzaSyB95w0w7b83HMnCghZleZfCzhNE9ie2g7c&maptype=satellite" % (lat,lon,img_size[0],img_size[1])

        context = ssl._create_unverified_context()
        req = urllib.request.urlopen(url_,context=context)

        with open("%s/img_%s_%.6f_%.6f.png" % (download_folder,tag,lat,lon),"wb") as fp:
            fp.write(req.read())

    def meters_per_pixel(lat,zoom):
        return 156543.03392 * math.cos(lat * math.pi / 180.0) / math.pow(2,zoom)

    step = 0.000828001 #92 meters: 92/111.111

    Lats = list(np.linspace(latB,latA,math.floor(abs(latB-latA)/step)))
    Lons = list(np.linspace(lonA,lonB,math.floor(abs(lonA-lonB)/step)))

    print(len(Lats))
    print(len(Lons))

    lat_iter=0
    for lat in Lats:
        lon_iter=0
        for lon in Lons:
            if os.path.exists("%s/img_%s_%.6f_%.6f.png" % (download_folder,'i_%d_j_%d' % (lat_iter,lon_iter),lat,lon)):
                print(".")
                continue
            else:
                print("downloading image...")
                download_url(lat,lon,'i_%d_j_%d' % (lat_iter,lon_iter),download_folder)
            lon_iter+=1
        lat_iter+=1


if __name__ == '__main__':
    args = parser.parse_args()

    if not(os.path.exists(args.predownload_path)):
        os.makedirs(args.predownload_path)
    
    transgeo_downloadsatellite_from_rectangle(args.predownload_path,args.latA,args.lonA,args.latB,args.lonB)