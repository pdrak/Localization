import os
import datetime
from pathlib import Path
from itertools import count
import json
import csv


class saving_files:

    def __init__(self, ):
        self._next_id = 1

    def create_file(self, data, topic, jsontime = 0):
        f = open("./localization_session{dt}/localization_{topic}/{id}.json".format(dt = jsontime, topic = topic, id = self._next_id), "w")
        json.dump(data, f)
        self._next_id += 1
        return f
    
    def create_csv(self, topic, jsontime, diff):
        f = open("./localization_session{dt}/localization_{topic}/diff.csv".format(dt = jsontime, topic = topic), "a", newline='')
        writer = csv.writer(f)
        #f.write(str(self._next_id) + "," + str(diff))
        writer.writerow([self._next_id -1,diff.total_seconds() * 1000])
        #f.close()

def create_folder(jsontime):
    os.makedirs(r'./localization_session{dt}'.format(dt = jsontime))

def create_subfolder(topic, jsontime):
    os.makedirs(r'./localization_session{dt}/localization_{topic}'.format(dt = jsontime, topic = topic))




#create_file(filename)

obj1 = saving_files()
obj2 = saving_files()
obj3 = saving_files()
