################################
### CERTH Drakoulis
################################
import os
import errno
import logging
import time
import datetime
from configargparse import ArgumentParser
import random
import pprint
import numpy as np
import torch
import copy
import glob
import json
from GPSPhoto import gpsphoto
from train import transgeo_inference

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
        

def make_json(ToolName, ToolId, lat, lon, mount, extID, frID):
    # header
    json_msg= {}
    json_msg['toolName'] = ToolName
    json_msg['toolID'] = ToolId
    json_msg['broadcast'] = True
            
    # body
    json_data = {}
    json_data['category'] = 'VisualSelfLoc#FRLocation'
    json_data['startTS'] = datetime.datetime.now().isoformat()
    json_location = {}
    json_location['geometryType'] = 'Point'
    json_location['coordinatePairs'] = [float(lat), float(lon)]
    json_data['locationData'] = json_location
    json_source = {}
    json_source['extID'] = extID
    json_source['frID'] = frID
    json_source['deviceSourceType'] = 'VisualSelfLoc'
    json_indata={}
    json_indata['type'] = 'SelfLocData'
    json_indata['creationTS'] = datetime.datetime.now().isoformat()
    json_indata['source'] = json_source
    json_tooldata={}
    json_tooldata['latitude'] = float(lat)
    json_tooldata['longitude'] = float(lon)
    json_tooldata['mounting'] = mount
    json_indata['toolData'] = [json_tooldata]
    json_includedData = [json_indata] 
    json_data['toolPayload'] = json_includedData
    json_msg['infoprioPayload'] = json_data    
    return json.dumps(json_msg)  


if __name__ == "__main__":
    
    # Parse the arguments
    script_name = os.path.basename(__file__)
    parser = ArgumentParser(description = script_name)
    parser.add_argument("--config", is_config_file=True, help="config file")
    parser.add_argument("--debug", action="store_true", help="save various intermediate files")
    parser.add_argument("--output_dir", required=True, help="path where to save output files")
    parser.add_argument("--dataset_path", required=True, help="path where is the dataset")
    parser.add_argument("--checkpoint_path", required=True, help="path where the inference model is located")
    parser.add_argument("--seed", default=161053, type=int, help="rng seed")
    parser.add_argument("--torch_device", default="cuda", help="[\'cpu\' \'cuda\' \'cuda:0\' etc...]")
    parser.add_argument("--camera_preconnected", action="store_true", help="flag to show if the pc is connected to the camera wifi before start")
    parser.add_argument("--queries_glob", help="a glob path with all the trajectory jpegs. If it exists, it does not connect to the camera and use these images as input instead")
    parser.add_argument("--query_img", default="", help="Do not use it. It is a placeholder to overwrite with the specific image url before passing args to inner script.")
    parser.add_argument("--broker_ip", help="If it exists, sends results to broker")
    parser.add_argument("--frID", default="FR000", help="example: FR00X")
    parser.add_argument("--max_frames", default=99999, type=int, help="max number of frames to run")
    parser.add_argument("--fuse", action="store_true", help="fuse with gps to improve accuracy")
    args = parser.parse_args()
    
    # Start logger
    if args.output_dir: mkdir(args.output_dir)
    logger = setup_logger(name = "logger", save_dir = args.output_dir, filename = script_name + ".log")
    print("\nSTART.")
    logger.info("\nSTART.")
    print("\nArguments:{}".format(pprint.pformat(args.__dict__)))
    logger.info("\nArguments:{}".format(pprint.pformat(args.__dict__)))
    
    # Set the general environemnt
    device = torch.device("cpu") if not torch.cuda.is_available() else torch.device(args.torch_device)
    random.seed(args.seed)
    
    # Connect to the camera
    if not args.queries_glob:
        t3 = time.time()
        if not args.camera_preconnected:
            from open_gopro import GoPro # IMPORTANT gopro.py (open-gopro==0.11.0) comment-out lines 365-369. Also, add logging.disable() in the beggining of the script.
            gopro = GoPro()
            gopro.open()
        from goprocam import GoProCamera # GoProCamera.py (goprocam==4.2.0) comment-out line 923 to disable path prints.
        goproCamera = GoProCamera.GoPro()
        time_from(t3, "CONNECTED TO CAMERA", logger, args.debug)

    # Connect to the broker
    ToolName = 'Visual based self-Localization'
    ToolId = 'LOC-SELF' 
    extID = 'LOC-SELF_01' 
    frID = args.frID
    mounting = "helmet"
    if args.broker_ip:
        PublishingTopic = 'fromtool-' + ToolId.lower()
        t4 = time.time()
        import paho.mqtt.client as mqtt
        client = mqtt.Client(ToolId)
        client.connect(args.broker_ip)
        time_from(t4, "CONNECTED TO BROKER", logger, args.debug)

    # Core loop
    frame_count = 0
    if args.queries_glob:
        queries = glob.glob(args.queries_glob)
        args.max_frames = len(queries)
    while frame_count < args.max_frames:
        t0 = time.time()
        
        # Set the inner environemnt
        inner_output_dir = os.path.join(args.output_dir, str(frame_count))
        inner_image_path = os.path.join(inner_output_dir, "last_capture.jpg")
        inner_gpu = None if args.torch_device == 'cpu' else args.torch_device.split(":")[-1] if args.torch_device.startswith("cuda:") else 0
        mkdir(inner_output_dir)
        
        # Capture and download image
        if not args.queries_glob:
            t5 = time.time()
            goproCamera.downloadLastMedia(goproCamera.take_photo(timer=0), inner_image_path)
            time_from(t5, "\nCAPTURED AND DOWNLOADED IMAGE", logger, args.debug)
        else:
            inner_image_path = queries[frame_count]
        
        # Visual localization
        t6 = time.time()
        lat, lon = transgeo_inference(inner_image_path, "Navacerrada", args.dataset_path, args.checkpoint_path, args.seed, int(inner_gpu), 1, None, False)
        time_from(t6, "DID LOCALIZATION", logger, args.debug)
        if args.debug:
            print(f"\nPredicted Location:  Lat: {lat}  Lon: {lon}")
            logger.info(f"\nPredicted Location: Lat: {lat} Lon: {lon}")

        # Fusion with GPS
        if args.fuse:
            try:
                meta = gpsphoto.getGPSData(inner_image_path)
                meta_lat = meta['Latitude']
                meta_lon = meta['Longitude']
                lat = np.average([lat, meta_lat])
                lon = np.average([lon, meta_lon])
            except:
                pass

        # Make JSON and send it to broker
        json_msg = make_json(ToolName, ToolId, lat, lon, mounting, extID, frID)
        with open(os.path.join(inner_output_dir, "best.json"), 'w', newline='') as json_file:
            json_file.write(json_msg)
        if args.broker_ip:
            client.publish(PublishingTopic, json_msg)
        
        # Prepare for the next frame
        frame_count += 1
        time_from(t0, "^^^^^^^^ FINISHED LOOP #" + str(frame_count), logger, args.debug)
