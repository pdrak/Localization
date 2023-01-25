import paho.mqtt.client as mqtt
from func import converts
import json
import cv2
import argparse

parser = argparse.ArgumentParser(description='Broker parameters.')
parser.add_argument('--BrokerIP', default='192.168.8.1', type=str) # 192.168.8.1
parser.add_argument('--topic', default = 'fromtool-loc-glt',type=str) # 'fromtool-loc-self'  fromtool-loc-ibl fromtool-loc-glt
parser.add_argument('--image_path', default = './fire_station.png',type=str, help = "It can be './fire_station.png', './collado_majaespino.png', './valdesqui.png' or './la_barranca.png'")

args = parser.parse_args()

def on_connect(client, userdata, flags, rc):
    if rc==0:
        print("connected OK Returned code=",rc)
    else:
        print("Bad connection Returned code=",rc)
    client.subscribe(args.topic, qos=0)

def on_disconnect(client, userdata, rc):
   print("Client Got Disconnected")
   if rc != 0:
       print('Unexpected MQTT disconnection. Will auto-reconnect')
   else:
       print('rc value:' + str(rc))

#Create a list to save the last message of each FR. The list is going to be updated every time the broker receives a message (see on message)
frlist = [[51.59052, 6.15917, "FR001"], # Intial values [latitude, longitude, FRID]. 
        [51.59052, 6.15917, "FR002"],
        [51.59052, 6.15917, "FR003"],
        [51.59052, 6.15917, "FR004"],
        [51.59052, 6.15917, "FR005"],
        [51.59052, 6.15917, "FR006"]]

def on_message(client, userdata, msg):
    print(f"Received `{msg.payload.decode()}` from `{msg.topic}` topic")
    myGlobalMessagePayload  = msg.payload.decode()
    data = json.loads(myGlobalMessagePayload)
##################### You need to change this part according to your message structure ##################################################
    jsonData = data['infoprioPayload']
    latitude = jsonData["locationData"]["coordinatePairs"][0]
    longitude = jsonData["locationData"]["coordinatePairs"][1]
    jsonToolPayload = jsonData["toolPayload"]
    jsonFR = jsonToolPayload[0]["source"]["frID"]
###########################################################################################################################################

    if jsonFR == "FR001" :
        frlist[0] = [latitude, longitude, jsonFR]
    elif jsonFR == "FR002":
        frlist[1] = [latitude, longitude, jsonFR]
    elif jsonFR == "FR003":
        frlist[2] = [latitude, longitude, jsonFR]
    elif jsonFR == "FR004":
        frlist[3] = [latitude, longitude, jsonFR]
    elif jsonFR == "FR005":
        frlist[4] = [latitude, longitude, jsonFR]
    elif jsonFR == "FR006":
        frlist[5] = [latitude, longitude, jsonFR]              

    ex1 = converts(pin_wanted = frlist, path = args.image_path) 
    ex1.draw_point()
    cv2.namedWindow('Map', cv2.WINDOW_AUTOSIZE)
    cv2.imshow("Map", ex1.im)
    cv2.waitKey(100)

def run():
    client = mqtt.Client(args.topic)
    client.on_connect = on_connect
    client.on_message = on_message
    client.on_disconnect = on_disconnect
    client.connect(args.BrokerIP)
    client.loop_forever() 

if __name__ == '__main__':
    run()
