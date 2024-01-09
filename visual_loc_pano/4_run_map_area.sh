################################
### CERTH Drakoulis, Karavarsamis
################################

xhost +local:docker

export MODE="MAP"
export CAMERA_PORT=8556
# CAMERA_TYPE: GOPRO_MAX, GOPRO_HERO10
export CAMERA_TYPE="GOPRO_HERO10"
export MAX_SCALE_FACTOR="1.0"
export HERO_SCALE_FACTOR="1.0"

sudo docker run \
    -it --gpus=all --net=host --privileged -p 8554:8554 \
    --env="DISPLAY" \
    --env MODE=$MODE \
    --env CAMERA_TYPE=$CAMERA_TYPE \
    --env CAMERA_PORT=$CAMERA_PORT \
    --env MAX_SCALE_FACTOR=$MAX_SCALE_FACTOR \
    --env HERO_SCALE_FACTOR=$HERO_SCALE_FACTOR \
    --name visual_loc_pano pdrak/visual_loc_pano:latest
    
xhost -local:docker
