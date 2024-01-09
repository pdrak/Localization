################################
### CERTH Drakoulis, Karavarsamis
################################

xhost +local:docker

export CAP_FPS=1
export BROKER_IP="192.168.8.1"
export QR1_LAT="45.19606"
export QR1_LON="6.6674418"
export QR1_ALT="1168"
export QR2_LAT="45.195976"
export QR2_LON="6.6674075"
export QR2_ALT="1168"
export QR3_LAT="45.195923"
export QR3_LON="6.6672826"
export QR3_ALT="1168"
export MODE="USE_MAP_CALIBRATED"

sudo docker run \
    -it --gpus=all --net=host --privileged -p 8554:8554 \
    -v /home/rescuer/Documents/GitHub/Localization/visual_loc_pano/fire_station_calib:/home/rescuer/Desktop/visual_loc_pano \
    --env="DISPLAY" \
    --env CAP_FPS=$CAP_FPS \
    --env BROKER_IP=$BROKER_IP \
    --env QR1_LAT=$QR1_LAT \
    --env QR1_LON=$QR1_LON \
    --env QR1_ALT=$QR1_ALT \
    --env QR2_LAT=$QR2_LAT \
    --env QR2_LON=$QR2_LON \
    --env QR2_ALT=$QR2_ALT \
    --env QR3_LAT=$QR3_LAT \
    --env QR3_LON=$QR3_LON \
    --env QR3_ALT=$QR3_ALT \
    --env MODE=$MODE \
    --name visual_loc_pano pdrak/visual_loc_pano:latest
    
xhost -local:docker
