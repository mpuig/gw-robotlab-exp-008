FROM gw008:dev
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ros-jazzy-tf2-ros-py && rm -rf /var/lib/apt/lists/*
RUN echo /usr/lib/python3/dist-packages > /opt/bench/lib/python3.12/site-packages/system.pth
