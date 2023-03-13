import math
import sys

OFFSET = 268435456
RADIUS = OFFSET / math.pi

def l_to_x(x):
    return int(round(OFFSET + RADIUS * x * math.pi / 180))

def l_to_y(y):
    return int(round(OFFSET - RADIUS * math.log((1 + math.sin(y*math.pi/180))/(1 - math.sin(y*math.pi/180)))/2))

def get_pixel(x,y,x_center,y_center,zoom_level):
    x_ret = (l_to_x(x) - l_to_x(x_center)) >> (21 - zoom_level)
    y_ret = (l_to_y(y) - l_to_y(y_center)) >> (21 - zoom_level)

    return x_ret, y_ret
