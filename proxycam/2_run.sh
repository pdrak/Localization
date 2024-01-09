################################
### CERTH Drakoulis, Karavarsamis
################################

xhost +local:docker

export HOST_IP="192.168.21.239"
export CAMERA_IP="172.21.134.51"
export CAMERA_PORT="8554"
export FORWARD_PORT_1="8555"
export FORWARD_PORT_2="8556"
# commands: 'stop', 'start', 'exit'
export CMDS="stop,start"

sudo docker run \
    -it --gpus=all --net=host --privileged \
    --env HOST_IP=$HOST_IP \
    --env CAMERA_IP=$CAMERA_IP \
    --env CAMERA_PORT=$CAMERA_PORT \
    --env FORWARD_PORT_1=$FORWARD_PORT_1 \
    --env FORWARD_PORT_2=$FORWARD_PORT_2 \
    --env CMDS=$CMDS \
    --name proxycam pdrak/proxycam:latest
    
xhost -local:docker
