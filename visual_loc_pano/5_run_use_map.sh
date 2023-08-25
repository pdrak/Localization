################################
### CERTH Drakoulis, Karavarsamis
################################

xhost +local:docker

export CAP_FPS=1
export BROKER_IP="0.0.0.0"
export MODEL_LAT=40.55777395
export MODEL_LON=23.02202422
export MODEL_ALT=0.0
export MODEL_NORTH=0.0
export SCALE_FACTOR=30.0
export MODE="USE_MAP"

sudo docker run \
    -it --gpus=all --net=host --privileged -p 8554:8554 \
    -v /home/rescuer/Desktop/visual_loc_pano:/home/rescuer/Desktop/visual_loc_pano \
    --env="DISPLAY" \
    --env CAP_FPS=$CAP_FPS \
    --env BROKER_IP=$BROKER_IP \
    --env MODEL_LAT=$MODEL_LAT \
    --env MODEL_LON=$MODEL_LON \
    --env MODEL_ALT=$MODEL_ALT \
    --env MODEL_NORTH=$MODEL_NORTH \
    --env SCALE_FACTOR=$SCALE_FACTOR \
    --env MODE=$MODE \
    --name visual_loc_pano docker.rescuer.inov.pt/visual_loc_pano:latest
    
xhost -local:docker
