################################
### CERTH Drakoulis, Karavarsamis
################################

xhost +local:docker

export MODE="MAP"

sudo docker run \
    -it --gpus=all --net=host --privileged -p 8554:8554 \
    --env="DISPLAY" \
    --env MODE=$MODE \
    --name visual_loc_pano pdrak/visual_loc_pano:latest
    
xhost -local:docker
