# DRAK-PATTAS

FROM pure/python:3.7-cuda10.2-cudnn7-runtime

RUN apt-key adv --keyserver keyserver.ubuntu.com --recv-keys A4B469963BF863CC
RUN apt-get update && apt-get install --no-install-recommends -y \
		iputils-ping \
		nano \
		netcat \
		python3-opencv \
		unzip \
    && apt-get clean

RUN pip install --upgrade pip \
	&& pip install numpy \
	&& pip install flask \
	&& pip install pillow \
	&& pip install argparse \
	&& pip install open3d \
	&& pip install opencv-python==4.5.2.52 \
	&& pip install plyfile \
	&& pip install torch \
	&& pip install fastapi[all] \
	&& pip install configargparse

RUN mkdir action 
ADD exec /action
ADD code /code

EXPOSE 5000 5500
RUN chmod +rx /action/exec
ENTRYPOINT ["bash", "/action/exec"]
