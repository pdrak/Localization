#################################
### CERTH Drakoulis, Karavarsamis
#################################

from configargparse import ArgumentParser
import datetime
import time
import json
import os
import paho.mqtt.client as mqtt
import numpy as np
from scipy.stats import circmean as circmean

ToolId = 'LOC-FUSION'
PublishingTopic = 'fromtool-' + ToolId.lower()

PREVIOUS_MEASUREMENT = None
QUALITY = None

def make_json_new(toolID, category, type, startTS, latitude=None, longitude=None, heading=None, altitude=None, mounting=None, quality=None, qualityHeading=None, outdoor=None, broadcast=True):
    json_msg= {}
    json_msg['toolID'] = toolID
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

def on_receiving_remote_msg(client, userdata, msg):
    global PREVIOUS_MEASUREMENT
    global QUALITY

    msg = msg.payload.decode()
    msg = json.loads(msg)

    LATEST_MEASUREMENT = (\
            msg['infoprioPayload']['toolData'][0]['latitude'],\
            msg['infoprioPayload']['toolData'][0]['longitude'],\
            msg['infoprioPayload']['toolData'][0]['heading'],\
            msg['infoprioPayload']['toolData'][0]['altitude'])

    dt_ = datetime.datetime.utcnow().isoformat()
    FILTERED_LAT = LATEST_MEASUREMENT[0] if PREVIOUS_MEASUREMENT==None else 0.75*LATEST_MEASUREMENT[0] + 0.25*PREVIOUS_MEASUREMENT[0]
    FILTERED_LON = LATEST_MEASUREMENT[1] if PREVIOUS_MEASUREMENT==None else 0.75*LATEST_MEASUREMENT[1] + 0.25*PREVIOUS_MEASUREMENT[1]
    FILTERED_HEA = LATEST_MEASUREMENT[2] if PREVIOUS_MEASUREMENT==None else np.rad2deg(circmean([LATEST_MEASUREMENT[2], LATEST_MEASUREMENT[2], LATEST_MEASUREMENT[2], PREVIOUS_MEASUREMENT[2]]))
    FILTERED_ALT = LATEST_MEASUREMENT[3] if PREVIOUS_MEASUREMENT==None else 0.75*LATEST_MEASUREMENT[3] + 0.25*PREVIOUS_MEASUREMENT[3]

    out_msg = make_json_new(
            toolID=ToolId,\
            category='FusionLoc#FRLocation',\
            type='FusLocData',\
            startTS=dt_,\
            latitude=FILTERED_LAT,\
            longitude=FILTERED_LON,\
            heading=FILTERED_HEA,\
            altitude=FILTERED_ALT,\
            quality=QUALITY)
                
    client.publish(PublishingTopic, out_msg)
    print(str(dt_) + " | LAT: " + str(FILTERED_LAT) + " | LON: " + str(FILTERED_LON) + " | HEA: " + str(FILTERED_HEA) + " | ALT: " + str(FILTERED_ALT))
    PREVIOUS_MEASUREMENT=LATEST_MEASUREMENT

if __name__ == '__main__':
    script_name = os.path.basename(__file__)
    parser = ArgumentParser(description = script_name)
    parser.add_argument("--broker_ip", default="127.0.0.1", help="sets the IP address of the message broker")
    parser.add_argument("--quality", default=100, type=int, help="quality to append on output json message")
    args = parser.parse_args()

    QUALITY = args.quality

    client = mqtt.Client(ToolId + '-' + str(time.time()))
    client.connect(args.broker_ip)
    client.subscribe(topic='fromdso-loc-ibl', qos=0)
    client.subscribe(topic='fromdso-loc-glt', qos=0)
    client.subscribe(topic='fromdso-loc-self', qos=0)
    client.on_message = on_receiving_remote_msg

    client.loop_start()
    while True:
        pass