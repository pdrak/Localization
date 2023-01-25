import paho.mqtt.client as mqtt
from petros_func import converts
import json
import cv2
import argparse
import time

parser = argparse.ArgumentParser(description='Broker parameters.')
parser.add_argument('--BrokerIP', default='192.168.8.1', type=str) # 192.168.8.1
parser.add_argument('--FRID', default = 'FR003', type=str)
parser.add_argument('--image_path', default = './fire_station.png',type=str, help = "It can be './fire_station.png', './collado_majaespino.png', './valdesqui.png' or './la_barranca.png'")
args = parser.parse_args()

def on_disconnect(client, userdata, rc):
   print("Client Got Disconnected")
   if rc != 0:
       print('Unexpected MQTT disconnection. Will auto-reconnect')
   else:
       print('rc value:' + str(rc))

modalities_list = [[51.59052, 6.15917, 'Vision'],
        [51.59052, 6.15917, 'Inertio'],
        [51.59052, 6.15917, 'Galileo']]

def on_message_vis(client, userdata, msg):
    print(f"Received `{msg.payload.decode()}` from `{msg.topic}` topic")
    myGlobalMessagePayload  = msg.payload.decode()
    data = json.loads(myGlobalMessagePayload)
    jsonData = data['infoprioPayload']
    latitude = jsonData["locationData"]["coordinatePairs"][0]
    longitude = jsonData["locationData"]["coordinatePairs"][1]
    jsonToolPayload = jsonData["toolPayload"]
    jsonFR = jsonToolPayload[0]["source"]["frID"]
    if jsonFR == args.FRID :
        modalities_list[0] = [latitude, longitude, 'Vision']            
    ex1 = converts(pin_wanted = modalities_list, path = args.image_path) 
    ex1.draw_point()
    cv2.namedWindow('Map', cv2.WINDOW_AUTOSIZE)
    cv2.imshow("Map", ex1.im)
    cv2.waitKey(10)
    
def on_message_inert(client, userdata, msg):
    print(f"Received `{msg.payload.decode()}` from `{msg.topic}` topic")
    myGlobalMessagePayload  = msg.payload.decode()
    data = json.loads(myGlobalMessagePayload)
    jsonData = data['infoprioPayload']
    latitude = jsonData["locationData"]["coordinatePairs"][0]
    longitude = jsonData["locationData"]["coordinatePairs"][1]
    jsonToolPayload = jsonData["toolPayload"]
    jsonFR = jsonToolPayload[0]["source"]["frID"]
    if jsonFR == args.FRID :
        modalities_list[1] = [latitude, longitude, 'Inertio']            
    ex1 = converts(pin_wanted = modalities_list, path = args.image_path) 
    ex1.draw_point()
    cv2.namedWindow('Map', cv2.WINDOW_AUTOSIZE)
    cv2.imshow("Map", ex1.im)
    cv2.waitKey(10)
    
def on_message_gal(client, userdata, msg):
    print(f"Received `{msg.payload.decode()}` from `{msg.topic}` topic")
    myGlobalMessagePayload  = msg.payload.decode()
    data = json.loads(myGlobalMessagePayload)
    jsonData = data['infoprioPayload']
    latitude = jsonData["locationData"]["coordinatePairs"][0]
    longitude = jsonData["locationData"]["coordinatePairs"][1]
    jsonToolPayload = jsonData["toolPayload"]
    jsonFR = jsonToolPayload[0]["source"]["frID"]
    if jsonFR == args.FRID :
        modalities_list[2] = [latitude, longitude, 'Galileo']            
    ex1 = converts(pin_wanted = modalities_list, path = args.image_path) 
    ex1.draw_point()
    cv2.namedWindow('Map', cv2.WINDOW_AUTOSIZE)
    cv2.imshow("Map", ex1.im)
    cv2.waitKey(10)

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
    
