import body
from multiprocessing.connection import wait
from fastapi import FastAPI, File, Header, Request, UploadFile
import uvicorn
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, FileResponse
import os
from threading import Thread
from goprocam import GoProCamera
from goprocam import constants
from open_gopro import GoPro
import socket
import cv2
from model_lowlight import Finetunemodel
from inference import DehazingModel
import torch
from network import DRN
import paho.mqtt.client as mqtt
import paho.mqtt.subscribe as subscribe
import json

BrokerIP= '192.168.248.205'
app = FastAPI()

@app.get("/denoise_on")
def change():
    os.environ["denoise_flag"] = "1"
    return 

@app.get("/denoise_off")
def change():
    os.environ["denoise_flag"] = "0"
    return 

@app.get("/detect_on")
def change():
    os.environ["detect_flag"] = "1"
    return 

@app.get("/detect_off")
def change():
    os.environ["detect_flag"] = "0"
    return 

@app.get("/bbox")
def get_bounding_box():
    msg = subscribe.simple('fromtool-sense-vision', hostname=BrokerIP)
    myGlobalMessagePayload  = msg.payload.decode()
    data = json.loads(myGlobalMessagePayload)
    return data['infoprioPayload']['toolPayload'][0]['toolData']


def connect_to_gopro():
    gopro = GoPro()
    gopro.open()
    goprocamera = GoProCamera.GoPro(constants.gpcontrol)
    goprocamera.video_settings(res='1080p', fps='15')
    goprocamera.gpControlSet(constants.Stream.WINDOW_SIZE, constants.Stream.WindowSize.R720)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    goprocamera.livestream("start")
    #Comment lines 89-91 in KeepAlive
    #Change Line 96 to sock.sendto(keep_alive_payload, ("10.5.5.9", 8554))
    Thread(target=GoProCamera.GoPro.KeepAlive, args=(goprocamera,), daemon=True).start()


if __name__ == "__main__":
    #Establish camera Connections
    connect_to_gopro()
    local_url = "udp://127.0.0.1:8554"
    vidcap = cv2.VideoCapture(local_url, cv2.CAP_FFMPEG)

    #Load Models
    device = torch.device("cuda:" + str(0) if (torch.cuda.is_available() and int(0) >= 0) else "cpu")
    # os.environ['denoise']="derain"
    os.environ['denoise_flag'] = "1"
    os.environ["detect_flag"] = "1"
    if(os.environ['denoise']=="dehaze"):
        path = "./code/weights_dehazing/17_model_G.pth"
        #Change on line 24 with [0] so it returns only the image without the depthmap
        denoise_model = DehazingModel(path, use_attention=True, ngf=32).to(device)
    elif(os.environ['denoise']=="derain"):
        denoise_model = DRN(channel=3, inter_iter=3, intra_iter=3, a_S=0.5, use_GPU=True)
        denoise_model = denoise_model.cuda()
        #Comment on line 189
        denoise_model.load_state_dict(torch.load("./code/weights_derain/net_latest.pth"))
        denoise_model.eval()
    elif(os.environ['denoise']=="lowlight"):
        path = "./code/weights_lowlight/weights_latest.pt"
        #comment on line 158
        denoise_model = Finetunemodel(path).to(device)
    else:
        denoise_model = 0
        print("Wrong key, options are: dehaze, derain, lowlight")
    detect_model = torch.hub.load("./code/yolov5-master", 'custom', 
        path="./code/yolov5s.pt", source="local") #'yolov5s', pretrained=True) #, trust_repo=True

    client = mqtt.Client('fromtool-sense-vision')
    BrokerIP= '192.168.248.205'
    client.connect(BrokerIP)

    #Start separate thread for pipeline
    Thread(target=body.main, args=(vidcap,denoise_model,detect_model,device,)).start()
    # body.main(vidcap,denoise_model,detect_model,device)

    #Run the server
    uvicorn.run(
    "main:app",
    host="0.0.0.0",
    port=5500
)
