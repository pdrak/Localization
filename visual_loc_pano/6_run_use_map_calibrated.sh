################################
### CERTH Drakoulis, Karavarsamis
################################

xhost +local:docker

export CAP_FPS=1
export BROKER_IP="0.0.0.0"
export QR1_LAT="40.557833899717856"
export QR1_LON="23.0220689859009"
export QR1_ALT="1.9"
export QR1_X="0"
export QR1_Y="0"
export QR2_LAT="40.557731679992216"
export QR2_LON="23.02202569187514"
export QR2_ALT="1.9"
export QR2_X="0"
export QR2_Y="0"
export QR3_LAT="40.55798197609298"
export QR3_LON="23.022104546800165"
export QR3_ALT="1.9"
export QR3_X="0"
export QR3_Y="0"
export MODE="USE_MAP_CALIBRATED"

sudo docker run \
    -it --gpus=all --net=host --privileged -p 8554:8554 \
    -v /home/rescuer/Desktop/visual_loc_pano:/home/rescuer/Desktop/visual_loc_pano \
    --env="DISPLAY" \
    --env CAP_FPS=$CAP_FPS \
    --env BROKER_IP=$BROKER_IP \
    --env QR1_LAT=$QR1_LAT \
    --env QR1_LON=$QR1_LON \
    --env QR1_ALT=$QR1_ALT \
    --env QR1_X=$QR1_X \
    --env QR1_Y=$QR1_Y \
    --env QR2_LAT=$QR2_LAT \
    --env QR2_LON=$QR2_LON \
    --env QR2_ALT=$QR2_ALT \
    --env QR2_X=$QR2_X \
    --env QR2_Y=$QR2_Y \
    --env QR3_LAT=$QR3_LAT \
    --env QR3_LON=$QR3_LON \
    --env QR3_ALT=$QR3_ALT \
    --env QR3_X=$QR3_X \
    --env QR3_Y=$QR3_Y \
    --env MODE=$MODE \
    --name visual_loc_pano docker.rescuer.inov.pt/visual_loc_pano:latest
    
xhost -local:docker
