import math
import numpy as np

def transform_to_earth_coordinates(dx, dy, dz, dyaw, model_lat, model_lon, model_alt, model_north):
    # based on FASTER codebase
    r1 = 6378137
    r2 = 6356752
    
    R = math.sqrt( ( (r1**2*math.cos(model_lat*math.pi/180))**2 + (r2**2*math.sin(model_lat*math.pi/180))**2) /
            ((r1*math.cos(model_lat*math.pi/180))**2 +(r2*math.sin(model_lat*math.pi/180))**2 ))
    
    d = math.sqrt(dx*dx + dz*dz) # distance from local 0,0
    b = math.atan(dx/dz) * 180 / np.pi # angle on local XZ plane
    b += model_north
    
    lat = math.degrees(math.asin( math.sin(math.radians(model_lat))*math.cos((d/R)) +
            math.cos(math.radians(model_lat))*math.sin((d/R))*math.cos(math.radians(b)) ))
    
    lon = model_lon + math.degrees(math.atan2( 
            math.sin(math.radians(b))*math.sin( (d/R))*math.cos(math.radians(model_lat)),
            math.cos( (d/R))-math.sin(math.radians(model_lat))*math.sin(math.radians(lat)) 
            ))
    
    alt = model_alt - dy
    
    hea = (dyaw * 180 / np.pi + model_north) % 360
    
    return lat, lon, alt, hea

def align_model_north():
    '''
    To use: 
    1) Create a 3d point inside the pointcloud which can be easily located on the building blueprints.
    2) Call it manually and draw on the blueprints all the point produced.
    3) It produces one point for every 10 degrees.
    '''
    reference_point_x = 8
    reference_point_z = 0.01
    model_latitude = 51.590324
    model_longtitude = 6.158756
    # for degrees in range(0,359,10):
    [a,b,c,d] = transform_to_earth_coordinates(
            reference_point_x, 0, reference_point_z, 0, model_latitude, model_longtitude, 0, 48.0)
    print("[ " + str(a) + ", ", str(b), "],")

if __name__ == "__main__":
    align_model_north()