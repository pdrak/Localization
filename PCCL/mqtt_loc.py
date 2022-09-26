# Python example 

import paho.mqtt.client as mqtt
import json
import time

def send_json_to_mqtt(pose):
    ToolName ='Visual based self-localization'
    ToolId ='loc-self'
            
    #If the MQTT client and broker are running on the same machine, then the, e.g., BrokerIP =”localhost”, but if they’re running on different machines then you need to provide the IP address of the DSO host machine, e.g., : BrokerIP =”192.137.21.1”
            
    BrokerIP= '192.168.100.12' #'localhost' #.
            
    PublishingTopic= 'fromtool-'+ ToolId #;
            
    #building header
    json_msg= {}
    json_msg['Tool_Name'] = ToolName
    json_msg['Tool_ID'] = ToolId
    json_msg['Broadcast'] = True
            
            
    #Build payload Jason
    json_data = {}
    json_coord = {}
    json_coord['latitude'] = 1.23
    json_coord['longitude'] = 1.23
    json_data['coordinates'] =  json_coord

    json_data['Heading'] = 1.23
    json_data['Altitude'] = 1.23

    json_relpos = {}
    json_relpos['dx'] = float(pose[0])
    json_relpos['dy'] = float(pose[1])
    json_relpos['dz'] = float(pose[2])
    json_relpos['dyaw'] = float(pose[3])
    json_relpos['dpitch'] = float(pose[4])
    json_relpos['droll'] = float(pose[5])
    #json_relpos = json.dumps(json_relpos) 
    json_data['relative_position'] =  json_relpos
    json_data['debug'] = {}
    json_data = json.dumps(json_data)               
    json_msg['Payload'] =  json_data    

    mqtt_qos = 1
            
    client = mqtt.Client(ToolId)
    client.connect(BrokerIP)
            
    #adding timestamp before publishing the message
    json_msg ['Tool_Timestamp '] =  time.time()
    json_msg = json.dumps(json_msg)        
            
    client.publish(PublishingTopic, json_msg) #, mqtt)

# def subscribe(client: mqtt):
#     def on_message(client, userdata, msg):
#         print(f"Received `{msg.payload.decode()}` from `{msg.topic}` topic")

#     client.subscribe('tobroker-SENSE-VISION')
#     client.on_message = on_message

# def run():
#     client = mqtt.Client(ToolId)
#     client.connect(BrokerIP)
#     subscribe(client)
#     client.loop_forever()


if __name__ == '__main__':
    send_json_to_mqtt()