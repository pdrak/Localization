################################
### CERTH Drakoulis, Karavarsamis
################################

xhost +local:docker

export CAP_FPS=1
export BROKER_IP="0.0.0.0"
export QR1_LAT="40.5578374"
export QR1_LON="23.0220602"
export QR1_ALT="1.9"
export QR2_LAT="40.558039193"
export QR2_LON="23.022005082"
export QR2_ALT="1.9"
export QR3_LAT="40.557537995"
export QR3_LON="23.022093428"
export QR3_ALT="1.9"
export MODE="USE_MAP"

sudo docker run \
    -it --gpus=all --net=host --privileged -p 8554:8554 \
    -v /home/rescuer/Documents/GitHub/Localization/visual_loc_pano:/home/rescuer/Desktop/visual_loc_pano \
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
    --name visual_loc_pano docker.rescuer.inov.pt/visual_loc_pano:latest
    
xhost -local:docker
