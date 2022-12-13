import time
import sys
import os
import json
import datetime
from torchvision import transforms as T
import paho.mqtt.client as mqtt
import torch
from PIL import Image
import numpy as np
from torch.autograd import Variable
import cv2

def main(vidcap,denoise,detect,device):
    #Connect to mqtt
    use_mqtt = True
    ToolName,PublishingTopic,ToolID,client = mqttConnect(use_mqtt)
    success = True
    count = 0
    if(os.environ["denoise"]=="derain"):
    	skip_steps = 30
    else:
    	skip_steps = 15
    
    while True:
        success, image = vidcap.read()
        count += 1
        if success and count % skip_steps == 0:
            image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            image_t = convert2tensor(image,device)
            if(os.environ["denoise_flag"] == "0"):
                if(os.environ["detect_flag"] == "1"):
                    det = getDetections(detect,image_t)
                else:
                    det = {}
            elif(os.environ["denoise_flag"] == "1"):
                if(os.environ["denoise"]=="derain"):
                    # image_t = Variable(image_t.cuda())
                    with torch.no_grad():
                        out = denoise(image_t)
                        out = torch.clamp(out,0.,1.)
                else:
                    out = denoise(image_t)
                if(os.environ["detect_flag"] == "1"):
                    det = getDetections(detect,out)
                else:
                    det = {}
            mqttConn(det,ToolName,PublishingTopic,ToolID,client)


def getDetections(detect_model,img) -> None:
    transform = T.ToPILImage()    
    img_pil = transform(img.squeeze(0))
    out_detections = detect_model(img_pil)
    json_data = out_detections.pandas().xywh[0]
    col = json_data.pop('label_Id')
    json_data.insert(0, 'label_Id', col)
    json_data = json_data.drop(["class"], axis=1)
    json_data = json_data.to_dict(orient = "records")
    return json_data

def mqttConnect(use_mqtt):
    if use_mqtt:
        ToolName = 'Robust vision'
        ToolID = 'SENSE-VISION'
        BrokerIP= '192.168.248.205' #'localhost' #.
        PublishingTopic= 'fromtool-'+ ToolID.lower()         
        client = mqtt.Client(ToolID)
        client.connect(BrokerIP)
        return ToolName,PublishingTopic,ToolID,client

def mqttConn(msg,ToolName,PublishingTopic,ToolID,client) -> None:
    json_msg= {}
    json_msg['toolName'] = ToolName
    json_msg['toolID'] = ToolID
    json_msg['broadcast'] = True  
    json_data = {}
    json_data['category'] = "RobustVision#VisualDetections"
    json_data['startTS'] = datetime.datetime.now().isoformat()

    json_source = {}
    json_source['extID'] = 'RV_01'
    json_source['frID'] = 'FR004'
    json_source['deviceSourceType'] = 'RobustVision'

    json_indata={}
    json_indata['type'] = 'Prediction'
    json_indata['creationTS'] = datetime.datetime.now().isoformat()
    json_indata['source'] = json_source

    #json_tooldata={}
    json_indata['toolData'] = msg
    json_includedData = [json_indata]
    json_data['toolPayload'] = json_includedData
    json_msg['infoprioPayload'] = json_data  
    json_msg_pub = json.dumps(json_msg) 

    client.publish(PublishingTopic,json_msg_pub)

def convert2tensor(image,device) -> torch.tensor:
    image = Image.fromarray(image)
    w, h = image.size
    if h>700:
        image = image.resize((w//2, h//2), Image.Resampling.BICUBIC)
    transform = T.ToTensor()
    image = transform(image).unsqueeze(0).to(device)
    return image

def convert2numpy(image_t) -> np.ndarray:
    return image_t.detach().squeeze(0).permute(1,2,0).cpu().numpy()
    
