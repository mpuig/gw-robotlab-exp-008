FROM ros:jazzy-ros-core@sha256:885b17f20c86b1217a9d4f4caee65069828fa0141d8d64e1bb3b85fa8af61765
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    curl python3-venv libgl1 libglfw3 build-essential automake flex bison \
    ros-jazzy-rosbag2-storage-mcap ros-jazzy-rosbag2-py ros-jazzy-ros2bag && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /tmp/requirements.txt
RUN python3 -m venv /opt/bench && /opt/bench/bin/pip install --no-cache-dir -r /tmp/requirements.txt
WORKDIR /opt/matiec
RUN curl -fsSL https://codeload.github.com/beremiz/matiec/tar.gz/dd35fae5004b5c678a8e31d0afe96fd504f7166b -o /tmp/m.tar.gz && \
    echo 'ff63f7cf1025621074daf1e069ec34f572ea640773e1640cab12c8c4f51b2a72  /tmp/m.tar.gz' | sha256sum -c - && \
    tar xzf /tmp/m.tar.gz --strip-components=1 && autoreconf -fi && ./configure && make -j3
ENV ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST PYTHONDONTWRITEBYTECODE=1
WORKDIR /bench
