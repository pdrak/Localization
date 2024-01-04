################################
### CERTH Drakoulis, Karavarsamis
################################

xhost +local:docker

export BROKER_IP="127.0.0.1"
export QUALITY=100

sudo docker run \
    -it \
    --net=host \
    --env BROKER_IP=$BROKER_IP \
    --env QUALITY=$QUALITY \
    --name fusion_loc pdrak/fusion_loc:latest
    
xhost -local:docker
