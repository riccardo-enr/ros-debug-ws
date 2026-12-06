# Setup: PX4 SITL and Gazebo

The PX4 pages debug a real offboard stack,
[uavlib-ros2](https://github.com/riccardo-enr/uavlib-ros2), flying PX4 SITL in
Gazebo. This page adds PX4, Gazebo and the uXRCE-DDS agent to the
[base setup](setup.md), natively or in the same distrobox.

| Component             | Version                         |
| --------------------- | ------------------------------- |
| ROS 2                 | Jazzy (Ubuntu 24.04)            |
| PX4-Autopilot         | `release/1.18` (v1.18 stable line) |
| Gazebo                | Harmonic (gz-sim 8)             |
| Micro XRCE-DDS Agent  | v2.4.3                          |
| `px4_msgs`            | `release/1.18`, shared underlay `~/px4/px4_ws_1.18` |

```mermaid
flowchart LR
  subgraph ros[ROS 2 Jazzy]
    node[position_pid_node<br/>+ arming FSM] <-- "/fmu/in/*, /fmu/out/*" --> agent[MicroXRCEAgent<br/>udp4 :8888]
    bridge[ros_gz clock bridge] -- /clock --> node
  end
  agent <-- "XRCE-DDS (UDP)" --> px4[PX4 SITL<br/>uxrce_dds_client]
  px4 <-- "gz transport<br/>sensors, motors, clock" --> gz[Gazebo Harmonic<br/>x500_vicon]
  gz -- clock --> bridge
```

Messages cross from uORB to ROS 2 only through the agent, and the node must be
built with the same message definitions as the firmware: `px4_msgs`
`release/1.18` for PX4 v1.18.

## 1. Gazebo and ROS–Gazebo bridge

=== "Ubuntu 24.04 (native)"

    PX4's `ubuntu.sh` (next step) installs Gazebo Harmonic from the OSRF apt
    repository. Add the ROS 2 side of the bridge:

    ```sh
    sudo apt install ros-jazzy-ros-gz 2>&1 | tee $WS/logs/apt-ros-gz.log
    ```

=== "distrobox (any distro)"

    Add the bridge to the Containerfile from the [base setup](setup.md) and
    rebuild the image; PX4's `ubuntu.sh` installs Gazebo inside the box in the
    next step.

    ```dockerfile
    FROM docker.io/osrf/ros:jazzy-desktop-full
    RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        ros-dev-tools gdb sudo ros-jazzy-ros-gz && rm -rf /var/lib/apt/lists/*
    ```

    The Gazebo GUI uses the host display through distrobox. With an NVIDIA GPU,
    create the box with `distrobox create --nvidia ...`; without it, run headless
    (the default in uavlib-ros2, `headless:=true`).

## 2. PX4 v1.18

Use a separate checkout, so an existing PX4 tree on another version stays
untouched. Track the `release/1.18` branch, not the `v1.18.0` tag: `px4_msgs`
`release/1.18` follows the branch, and the tag is already one constant behind
it in `VehicleCommand.msg`.

```sh
git clone -b release/1.18 --recursive https://github.com/PX4/PX4-Autopilot.git ~/px4/PX4-Autopilot-1.18 2>&1 | tee $WS/logs/clone-px4.log
```

```sh
bash ~/px4/PX4-Autopilot-1.18/Tools/setup/ubuntu.sh 2>&1 | tee $WS/logs/px4-ubuntu-sh.log
```

Build the SITL binary only (`make px4_sitl gz_x500` would also launch it):

```sh
cd ~/px4/PX4-Autopilot-1.18 && make px4_sitl 2>&1 | tee $WS/logs/build-px4-sitl.log
```

Point the tools at this tree, in every shell (or your shell rc):

```sh
export PX4_AUTOPILOT=~/px4/PX4-Autopilot-1.18
```

!!! note "Build PX4 before uavlib-ros2"
    uavlib-ros2's install step copies its `gz_x500_vicon` airframe and
    `x500_vicon` model into `$PX4_AUTOPILOT`, including
    `build/px4_sitl_default/`. If PX4 is not built yet, the copy is skipped
    silently and PX4 later fails to find the airframe.

## 3. Micro XRCE-DDS Agent

The version PX4 v1.18 documents, built from source:

```sh
git clone -b v2.4.3 https://github.com/eProsima/Micro-XRCE-DDS-Agent.git ~/px4/Micro-XRCE-DDS-Agent 2>&1 | tee $WS/logs/clone-xrce-agent.log
```

```sh
(cmake -S ~/px4/Micro-XRCE-DDS-Agent -B ~/px4/Micro-XRCE-DDS-Agent/build && cmake --build ~/px4/Micro-XRCE-DDS-Agent/build -j && sudo cmake --install ~/px4/Micro-XRCE-DDS-Agent/build && sudo ldconfig /usr/local/lib/) 2>&1 | tee $WS/logs/build-xrce-agent.log
```

## 4. uavlib-ros2 in Debug

Three of its submodules use SSH URLs, so cloning needs a GitHub SSH key with
access to them:

```sh
git clone --recurse-submodules git@github.com:riccardo-enr/uavlib-ros2.git ~/code/uavlib-ros2 2>&1 | tee $WS/logs/clone-uavlib.log
```

`px4_msgs` lives in a **shared underlay workspace**, built once and used by
every PX4 v1.18 project (uavlib-ros2, i_mppi_ros2), on the stable
`release/1.18` branch:

```sh
git clone -b release/1.18 https://github.com/PX4/px4_msgs.git ~/px4/px4_ws_1.18/src/px4_msgs 2>&1 | tee $WS/logs/clone-px4-msgs.log
```

```sh
cd ~/px4/px4_ws_1.18 && source /opt/ros/jazzy/setup.bash && colcon build --cmake-args -DCMAKE_BUILD_TYPE=Release 2>&1 | tee $WS/logs/build-px4-msgs-1.18.log
```

```sh
export PX4_MSGS_WS=~/px4/px4_ws_1.18
```

!!! warning "`vehicle_status` is `_v4` on PX4 v1.18"
    Versioned messages are published as `<topic>_v<N>`. `VehicleStatus` went
    from version 1 (PX4 v1.17) to 4, so a node still subscribed to
    `/fmu/out/vehicle_status_v1` gets nothing, with no error.

Until [uavlib-ros2#49](https://github.com/riccardo-enr/uavlib-ros2/issues/49)
removes the vendored `src/px4_msgs` submodule (`release/1.17`), tell colcon to
skip it, or it shadows the underlay:

```sh
touch ~/code/uavlib-ros2/src/px4_msgs/COLCON_IGNORE
```

Build in Debug, on top of the underlay. Its own `pixi run ros2-build` builds `Release`, which shows
`<optimized out>` in the debugger. The MPPI nodes (CUDA) and the NMPC node
(acados) are skipped when those are missing; the PID stack the guide uses needs
neither.

```sh
cd ~/code/uavlib-ros2 && source /opt/ros/jazzy/setup.bash && source $PX4_MSGS_WS/install/setup.bash && colcon build --symlink-install --cmake-args -DCMAKE_BUILD_TYPE=Debug -DCMAKE_EXPORT_COMPILE_COMMANDS=ON 2>&1 | tee $WS/logs/build-uavlib.log
```

Check the airframe reached PX4:

```sh
ls $PX4_AUTOPILOT/build/px4_sitl_default/etc/init.d-posix/airframes/4101_gz_x500_vicon
```

For clangd, link the database at the uavlib-ros2 root:

```sh
ln -sf ~/code/uavlib-ros2/build/uavlib_ros2/compile_commands.json ~/code/uavlib-ros2/compile_commands.json
```

## 5. Smoke test

One launch starts PX4 SITL, Gazebo, the agent, the clock bridge and the PID
stack. Add `headless:=false` to see the Gazebo GUI.

```sh
cd ~/code/uavlib-ros2 && source install/setup.bash && ros2 launch uavlib_bringup bringup.launch.py controller:=pid px4_dir:=$PX4_AUTOPILOT 2>&1 | tee $WS/logs/sitl-pid.log
```

In a second shell, check that PX4 data reaches ROS 2:

```sh
cd ~/code/uavlib-ros2 && source install/setup.bash && ros2 topic echo --once /fmu/out/vehicle_odometry 2>&1 | tee $WS/logs/echo-odometry.log
```

It works when:

- the PX4 output in `sitl-pid.log` shows `INFO [uxrce_dds_client] successfully
  created rt/fmu/out/... data writer` lines;
- the echo prints one `VehicleOdometry` message, with `position` in NED;
- the drone arms and takes off in Gazebo.

If the echo hangs, see [Troubleshooting](troubleshooting.md): usually the agent
is not running, or `ROS_DOMAIN_ID` differs between the shells.

## Humble on Ubuntu 22.04

The same steps work on a Humble machine (`osrf/ros:humble-desktop-full`,
`/opt/ros/humble`), with these differences:

- **Gazebo is still Harmonic.** PX4 v1.18 supports only Gazebo Harmonic or
  newer ("the only supported version of Gazebo for Ubuntu 22.04 and onwards",
  [PX4 docs](https://docs.px4.io/main/en/sim_gazebo_gz/)); `ubuntu.sh` installs
  Harmonic on 22.04 as well. Gazebo **Fortress**, Humble's default pairing, is
  not supported by PX4's `gz` SITL.
- The ROS–Gazebo bridge for Harmonic on Humble is the non-default
  `ros-humble-ros-gzharmonic`, not `ros-humble-ros-gz` (which targets Fortress).
- uavlib-ros2 targets Jazzy; building it on Humble is untested.
