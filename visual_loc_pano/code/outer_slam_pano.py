################################
### CERTH Drakoulis, Karavarsamis
################################

import time
import os
from configargparse import ArgumentParser
import pprint
import numpy as np
import paho.mqtt.subscribe as subscribe
import errno
import math
import logging
import datetime
import json
import socket
import sys
from PIL import Image
from pyzbar.pyzbar import decode
import base64
import cv2
from io import StringIO
from Equirec2Perspec import Equirectangular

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

def mkdir(path:str):
    try:
        os.makedirs(path)
    except OSError as e:
        if e.errno != errno.EEXIST: raise ValueError("Invalid output path!")

def time_from(start_time, description, logger, debug=True):
    end_time = time.time() - start_time
    delta_str = str(datetime.timedelta(seconds=end_time))
    if debug:
        print("\n" + description + ": " + delta_str)
        logger.info("\n" + description + ": " + delta_str)
    return end_time

def transform_to_earth_coordinates(dx, dy, dz, dyaw, model_lat, model_lon, model_alt, model_north):
    # based on FASTER codebase
    r1 = 6378137
    r2 = 6356752
    
    R = math.sqrt( ( (r1**2*math.cos(model_lat*math.pi/180))**2 + (r2**2*math.sin(model_lat*math.pi/180))**2) /
            ((r1*math.cos(model_lat*math.pi/180))**2 +(r2*math.sin(model_lat*math.pi/180))**2 ))
    
    d = math.sqrt(dx*dx + dz*dz) # distance from local 0,0

    if dz==0:
        b = 90*np.sign(dx)
    else:
        if dz>0:
            b = math.atan(dx/dz) * 180 / np.pi # angle on local XZ plane
        else:
            b = 180 + math.atan(-dx/dz) * 180 / np.pi

    b += model_north % 360
    
    lat = math.degrees(math.asin( math.sin(math.radians(model_lat))*math.cos((d/R)) +
            math.cos(math.radians(model_lat))*math.sin((d/R))*math.cos(math.radians(b)) ))
    
    lon = model_lon + math.degrees(math.atan2( 
            math.sin(math.radians(b))*math.sin( (d/R))*math.cos(math.radians(model_lat)),
            math.cos( (d/R))-math.sin(math.radians(model_lat))*math.sin(math.radians(lat)) 
            ))
    
    alt = model_alt - dy
    
    hea = (dyaw * 180 / np.pi + model_north) % 360

    return lat, lon, alt, hea

def detect_QR(equ):
    results = []
    found = False

    #thetaphis = [(-90,0),(0,-180),(0,-90),(0,0),(0,90),(90,0)] # cuboid decomposition
    thetaphis = []
    for i in range(-90,90,45):
        for j in range(-90,90,45):
            thetaphis.append((i,j))

    for thetaphi in thetaphis:
        theta = thetaphi[0]
        phi = thetaphi[1]

        if found == True:
            return (True,results[0][2])

        img = equ.GetPerspective(90, theta, phi, 512, 512) # Specify parameters(FOV, theta, phi, height, width)
        im = Image.fromarray(np.uint8(img))
        b, g, r = im.split()
        im = Image.merge("RGB", (r, g, b))

        #im.save('qrcode_theta_%d_phi_%d.png' % (theta,phi))

        ret = decode(img)
        if ret  == []:
            continue

        for barcode in ret:
            myData = barcode.data.decode("utf-8")
            results.append((theta,phi,myData))
            found = True
            break

    return (False,None)

def make_json_new(toolID, sourceID, category, type, startTS, latitude=None, longitude=None, heading=None, altitude=None, mounting=None, quality=None, qualityHeading=None, outdoor=None, broadcast=True):
    json_msg= {}
    json_msg['toolID'] = toolID
    json_msg['sourceID'] = sourceID
    json_msg['broadcast'] = broadcast

    json_infopriopayload = {}
    json_infopriopayload['category'] = category
    json_infopriopayload['type'] = type
    json_infopriopayload['startTS'] = startTS

    json_tooldata={}
    if latitude != None: json_tooldata['latitude'] = float(latitude)
    if longitude != None: json_tooldata['longitude'] = float(longitude)
    if heading != None: json_tooldata['heading'] = float(heading)
    if altitude != None: json_tooldata['altitude'] = float(altitude)
    if mounting != None: json_tooldata['mounting'] = str(mounting)
    if quality != None: json_tooldata['quality'] = float(quality)
    if qualityHeading != None: json_tooldata['qualityHeading'] = float(qualityHeading)
    if outdoor != None: json_tooldata['outdoor'] = bool(outdoor)
    
    json_tooldata_list = [json_tooldata]
    json_infopriopayload['toolData'] = json_tooldata_list
    json_msg['infoprioPayload'] = json_infopriopayload
     
    return json.dumps(json_msg)

if __name__ == "__main__":
    
    # Parse arguments
    script_name = os.path.basename(__file__)
    parser = ArgumentParser(description = script_name)
    parser.add_argument("--config", is_config_file=True, help="config file")
    parser.add_argument("--from_vs_code", action="store_true", help="flag so that the script knows it is called in vscode and not docker")
    parser.add_argument("--debug", action="store_true", help="save various intermediate files")
    parser.add_argument("--output_dir", required=True, help="path where to save output files")
    parser.add_argument("--broker_ip", help="If it exists, sends results to broker")
    parser.add_argument("--socket_path", default="", help="path to unix-domain socket")
    parser.add_argument("--frID", default="defaultFR", help="")
    parser.add_argument("--cap_fps", default=2.0, type=float, help="qr coordinates")
    parser.add_argument("--qr1_lat", default=0.0, type=float, help="qr coordinates")
    parser.add_argument("--qr1_lon", default=0.0, type=float, help="qr coordinates")
    parser.add_argument("--qr1_alt", default=0.0, type=float, help="qr coordinates")
    parser.add_argument("--qr2_lat", default=0.0, type=float, help="qr coordinates")
    parser.add_argument("--qr2_lon", default=0.0, type=float, help="qr coordinates")
    parser.add_argument("--qr2_alt", default=0.0, type=float, help="qr coordinates")
    parser.add_argument("--use_galileo", action="store_true", help="use galileo for qr coordinates")
    args = parser.parse_args()
    
    # Initial arrangements
    pwd = os.path.dirname(args.socket_path)
    socket_file = os.path.basename(args.socket_path)
    if os.path.exists(os.path.join(pwd, ".SendImage")):
        os.remove(os.path.join(pwd, ".SendImage"))

    # Executed in vscode only code
    if args.from_vs_code:
        import subprocess
        os.environ['LD_LIBRARY_PATH'] = os.environ['LD_LIBRARY_PATH'] + ":" + "/home/rescuer/Documents/GitHub/Localization/visual_loc_pano/stella_vslam/build/lib"
        if os.path.exists(args.socket_path):
            os.remove(args.socket_path)
        subprocess.Popen("./run_camera_slam -v ./orb_vocab.fbow -G 0 -n 0 -c ../example/aist/equirectangular.yaml -P 0.0 -M -d 1 -H 10.5.5.9 -p 8554 -S " + socket_file, cwd=pwd, shell=True)
        
    # Start logging
    if args.output_dir: mkdir(args.output_dir)
    logger = setup_logger(name = "logger", save_dir = args.output_dir, filename = script_name + ".log")
    print("\nSTART.")
    logger.info("\nSTART.")
    print("\nArguments:{}".format(pprint.pformat(args.__dict__)))
    logger.info("\nArguments:{}".format(pprint.pformat(args.__dict__)))
    
    # Connect to broker
    ToolId = 'LOC-SELF' 
    frID = args.frID
    if args.broker_ip:
        PublishingTopic = 'fromtool-' + ToolId.lower()
        import paho.mqtt.client as mqtt
        client = mqtt.Client(ToolId)
        t4 = time.time()
        client.connect(args.broker_ip)
        
        # Retrieve FRID
        msg = subscribe.simple('config-info', qos=0, retained=False, hostname=args.broker_ip)
        print("\nRETRIEVING FRID FROM BROCKER (topic: config-info produced by DSO)...")
        logger.info("\nRETRIEVING FRID FROM BROCKER (topic: config-info produced by DSO)...")
        time_from(t4, "CONNECTED TO BROKER", logger, args.debug)
        myGlobalMessagePayload = msg.payload.decode()
        frID = json.loads(myGlobalMessagePayload)['frID']

    # Connection to camera
    t3 = time.time()
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.connect(args.socket_path)
    except socket.error:
        print("\nCONNECTION TO CAMERA SOCKET FAILED!")
        logger.info("\nCONNECTION TO CAMERA SOCKET FAILED!")
        sys.exit(1)
    time_from(t3, "CONNECTED TO CAMERA SOCKET", logger, args.debug)

    # Core loop
    frame_count = 1
    while True:
        t0 = time.time()
        circ_buff = ""
        idx_start = -1
        idx_end = -1

        # Read from camera socket
        data = sock.recv(2500000)
        if len(data) == 0:
            sys.exit(1)

        # Get matrix values
        data = data.decode('utf-8')
        circ_buff += data
        idx_start = circ_buff.rfind('--START-BUF--')
        idx_end = circ_buff.rfind('--END-BUF--')
        if idx_start == -1 or idx_end == -1:
            continue
        if circ_buff[idx_start:idx_end+len('--END-BUF--')] == "":
            continue
        tokens = circ_buff[idx_start+len('--START-BUF--'):idx_end].split(',')
        nums = [float(x) for x in tokens[0:16]]

        # Get image - calibration mode
        calibrating = False
        if len(tokens) == 17:
            calibrating = True
            image_b64 = tokens[16][:-1] # trim /n at the end
            bin_data = base64.b64decode(image_b64)
            img_arr = np.asarray(bytearray(bin_data), dtype=np.uint8)
            img_cv2 = cv2.imdecode(img_arr, cv2.IMREAD_COLOR)
            equ = Equirectangular(img_cv2)
            found, qr = detect_QR(equ)

        if args.debug:
            print("\n" + ("CALIBRATING!! " if calibrating else "") + str(nums))
            logger.info("\n" + ("CALIBRATING!! " if calibrating else "") + str(nums))

        circ_buff = circ_buff.replace(circ_buff[idx_start:idx_end+len('--END-BUF--')], "")
        idx_start = -1
        idx_end = -1
        
        # Transform to global coordiantes
        lat, lon, alt, hea = transform_to_earth_coordinates(args.scale_factor*nums[3], 0, args.scale_factor*nums[11], \
                                                            0, args.model_lat, args.model_lon, args.model_alt, args.model_north)
        
        # Make JSON and send to broker
        json_msg = make_json_new(ToolId, frID+"#FR", "VisualSelfLoc#FRLocation", datetime.datetime.utcnow(), "timestamp", lat, lon, hea, alt, "helmet")
        mkdir(os.path.join(args.output_dir, str(frame_count)))
        with open(os.path.join(args.output_dir, str(frame_count), "best.json"), 'w', newline='') as json_file:
            json_file.write(json_msg)
        if args.broker_ip:
            client.publish(PublishingTopic, json_msg)
        
        # Prepare for next frame
        frame_time = time_from(t0, "*** LOOP " + str(frame_count) + " TOTAL TIME", logger, args.debug)
        frame_count += 1
        wait_for = 1.0 / args.cap_fps - frame_time
        if wait_for > 0:
            time.sleep(wait_for)
