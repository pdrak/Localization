################################
### CERTH Drakoulis, Karavarsamis
################################

xhost +local:docker

export CAP_FPS=2
export BROKER_IP="192.168.21.239"
export CAMERA_PORT=8556
# CAMERA_TYPE: GOPRO_MAX, GOPRO_HERO10
export CAMERA_TYPE="GOPRO_HERO10"
export MAX_SCALE_FACTOR="1.0"
export HERO_SCALE_FACTOR="1.0"
export QR1_LAT="40.55745559149794"
export QR1_LON="23.021550274031505"
export QR1_ALT="0"
export QR2_LAT="40.5575801418409"
export QR2_LON="23.021411870261833"
export QR2_ALT="0"
export QR3_LAT="40.55749098732867"
export QR3_LON="23.021779332875425"
export QR3_ALT="0"
export MODE="USE_MAP"
export FUSION_CALIB="True"

sudo docker run \
    -it --gpus=all --net=host --privileged -p 8554:8554 \
    -v /home/rescuer/Documents/GitHub/Localization/visual_loc_pano:/home/rescuer/Desktop/visual_loc_pano \
    --env="DISPLAY" \
    --env CAP_FPS=$CAP_FPS \
    --env CAMERA_TYPE=$CAMERA_TYPE \
    --env MAX_SCALE_FACTOR=$MAX_SCALE_FACTOR \
    --env HERO_SCALE_FACTOR=$HERO_SCALE_FACTOR \
    --env BROKER_IP=$BROKER_IP \
    --env CAMERA_PORT=$CAMERA_PORT \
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
    --env FUSION_CALIB=$FUSION_CALIB \
    --name visual_loc_pano pdrak/visual_loc_pano:latest
    
xhost -local:docker
