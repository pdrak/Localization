import paho.mqtt.client as mqtt
from petros_func import converts
import json
import cv2
import argparse
import time
from saving_messages import obj1, obj2, obj3, create_folder, create_subfolder
from datetime import datetime

parser = argparse.ArgumentParser(description='Broker parameters.')
parser.add_argument('--BrokerIP', default='192.168.8.1', type=str) # 192.168.8.1
parser.add_argument('--FRID', default = 'FR002', type=str)
parser.add_argument('--image_path', default = './modane_map_resized.jpg',type=str, help = "It can be './fire_station.png', './collado_majaespino.png', './valdesqui.png', './la_barranca.png' or './modane_map_resized.jpg'")
args = parser.parse_args()
dtime = time.strftime("%Y%m%d-%H%M%S")
time_diff_self = [datetime.now().isoformat()]
time_diff_ibl = [datetime.now().isoformat()]
time_diff_glt = [datetime.now().isoformat()]
create_folder(jsontime = dtime)
create_subfolder(topic='fromtool-loc-self', jsontime = dtime)
create_subfolder(topic='fromtool-loc-ibl', jsontime = dtime)
create_subfolder(topic='fromtool-loc-glt', jsontime = dtime)

def on_disconnect(client, userdata, rc):
   print("Client Got Disconnected")
   if rc != 0:
       print('Unexpected MQTT disconnection. Will auto-reconnect')
   else:
       print('rc value:' + str(rc))

modalities_list = [
    [0, 0, 'Vision'],
    [0, 0, 'Inertio'],
    [0, 0, 'Galileo']
    ]

def on_message_vis(client, userdata, msg):
    print(f"Received `{msg.payload.decode()}` from `{msg.topic}` topic")
    myGlobalMessagePayload  = msg.payload.decode()
    data = json.loads(myGlobalMessagePayload)
    jsonData = data['infoprioPayload']
    latitude = jsonData["locationData"]["coordinatePairs"][0]
    longitude = jsonData["locationData"]["coordinatePairs"][1]
    jsonToolPayload = jsonData["toolPayload"]
    jsonFR = jsonToolPayload[0]["source"]["frID"]
    jsontime = jsonToolPayload[0]["creationTS"]
    time_diff_self.append(jsontime)
    if jsonFR == args.FRID :
        modalities_list[0] = [latitude, longitude, 'Vision'] 
    obj1.create_file(data = data, jsontime = dtime, topic='fromtool-loc-self')
    obj1.create_csv(topic = 'fromtool-loc-self', jsontime = dtime, diff = (datetime.strptime(time_diff_self[1], "%Y-%m-%dT%H:%M:%S.%f")-datetime.strptime(time_diff_self[0], "%Y-%m-%dT%H:%M:%S.%f")))     
    del time_diff_self[0]
    ex1 = converts(pin_wanted = modalities_list, path = args.image_path)  
    ex1.draw_point()
    cv2.namedWindow('Map', cv2.WINDOW_AUTOSIZE)
    cv2.resizeWindow("Map", 946,723)
    cv2.imshow("Map", ex1.im)
    cv2.waitKey(20)
    
def on_message_inert(client, userdata, msg):
    print(f"Received `{msg.payload.decode()}` from `{msg.topic}` topic")
    myGlobalMessagePayload  = msg.payload.decode()
    data = json.loads(myGlobalMessagePayload)
    jsonData = data['infoprioPayload']
    latitude = jsonData["locationData"]["coordinatePairs"][0]
    longitude = jsonData["locationData"]["coordinatePairs"][1]
    jsonToolPayload = jsonData["toolPayload"]
    jsonFR = jsonToolPayload[0]["source"]["frID"]
    jsontime = jsonToolPayload[0]["creationTS"]
    time_diff_ibl.append(jsontime)
    if jsonFR == args.FRID :
        modalities_list[1] = [latitude, longitude, 'Inertio']
    obj2.create_file(data = data, jsontime = dtime, topic='fromtool-loc-ibl')
    obj2.create_csv(topic = 'fromtool-loc-ibl', jsontime = dtime, diff = (datetime.strptime(time_diff_ibl[1], "%Y-%m-%dT%H:%M:%S.%f")-datetime.strptime(time_diff_ibl[0], "%Y-%m-%dT%H:%M:%S.%f")))     
    del time_diff_ibl[0]        
    ex1 = converts(pin_wanted = modalities_list, path = args.image_path) 
    ex1.draw_point()
    cv2.namedWindow('Map', cv2.WINDOW_AUTOSIZE)
    cv2.resizeWindow("Map", 946,723)
    cv2.imshow("Map", ex1.im)
    cv2.waitKey(20)
    
def on_message_gal(client, userdata, msg):
    print(f"Received `{msg.payload.decode()}` from `{msg.topic}` topic")
    myGlobalMessagePayload  = msg.payload.decode()
    data = json.loads(myGlobalMessagePayload)
    jsonData = data['infoprioPayload']
    latitude = jsonData["locationData"]["coordinatePairs"][0]
    longitude = jsonData["locationData"]["coordinatePairs"][1]
    jsonToolPayload = jsonData["toolPayload"]
    jsonFR = jsonToolPayload[0]["source"]["frID"]
    jsontime = jsonToolPayload[0]["creationTS"]
    time_diff_glt.append(jsontime)
    if jsonFR == args.FRID :
        modalities_list[2] = [latitude, longitude, 'Galileo']
    obj3.create_file(data = data, jsontime = dtime, topic='fromtool-loc-glt')
    obj3.create_csv(topic = 'fromtool-loc-glt', jsontime = dtime, diff = (datetime.strptime(time_diff_glt[1], "%Y-%m-%dT%H:%M:%S.%f")-datetime.strptime(time_diff_glt[0], "%Y-%m-%dT%H:%M:%S.%f")))     
    del time_diff_glt[0]           
    ex1 = converts(pin_wanted = modalities_list, path = args.image_path) 
    ex1.draw_point()
    cv2.namedWindow('Map', cv2.WINDOW_AUTOSIZE)
    cv2.resizeWindow("Map", 946,723)
    cv2.imshow("Map", ex1.im)
    cv2.waitKey(20)

client_vis = mqtt.Client('fromtool-loc-self')
client_inert = mqtt.Client('fromtool-loc-ibl')
client_gal = mqtt.Client('fromtool-loc-glt')

def run():
    client_vis.connect(args.BrokerIP)
    client_vis.subscribe(topic='fromtool-loc-self', qos=0)
    client_vis.on_message = on_message_vis
    client_vis.on_disconnect = on_disconnect
    client_vis.loop_start()
    
    client_inert.connect(args.BrokerIP)
    client_inert.subscribe(topic='fromtool-loc-ibl', qos=0)
    client_inert.on_message = on_message_inert
    client_inert.on_disconnect = on_disconnect
    client_inert.loop_start()
    
    client_gal.connect(args.BrokerIP)
    client_gal.subscribe(topic='fromtool-loc-glt', qos=0)
    client_gal.on_message = on_message_gal
    client_gal.on_disconnect = on_disconnect
    client_gal.loop_start()
    
    while True:
        pass

if __name__ == '__main__':
    try:
        run()
    except KeyboardInterrupt:
        client_vis.loop_stop()
        client_inert.loop_stop()
        client_gal.loop_stop()
        time.sleep(1)
        print("\nThreads terminated successfully!")
    
