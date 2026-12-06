# Debugging ROS 2 nodes with PX4

A node that flies PX4 has two problems a plain ROS 2 node does not have:
stopping it in the debugger changes what the aircraft does, and several bugs
never produce an error, only silence. This page uses
[uavlib-ros2](https://github.com/riccardo-enr/uavlib-ros2)'s cascaded PID stack
(`controller:=pid`) on PX4 v1.18 SITL in Gazebo. Do the
[PX4 setup](setup-px4.md) first.

```mermaid
flowchart LR
  subgraph ros[ROS 2 nodes]
    ref[lemniscate_setpoint_publisher] -- "/position_controller/reference" --> pid[position_pid]
    arm[offboard_arm]
  end
  pid -- "/fmu/in/vehicle_rates_setpoint<br/>/fmu/in/offboard_control_mode (10 Hz)" --> agent[MicroXRCEAgent]
  arm -- "/fmu/in/vehicle_command" --> agent
  agent -- "/fmu/out/vehicle_odometry<br/>/fmu/out/vehicle_status_v4" --> pid & arm
  agent <-- "XRCE-DDS, UDP 8888" --> px4[PX4 SITL<br/>uxrce_dds_client ⇄ uORB]
  px4 <-- "gz transport" --> gz[Gazebo Harmonic]
  gz -- "/clock (ros_gz bridge)" --> ros
```

Every PX4 topic crosses the agent. On the ROS 2 side the publisher is not a
node: `ros2 topic info -v` lists it as `_CREATED_BY_BARE_DDS_APP_`.

## 1. Get a debugger on a node in the launch file

`bringup.launch.py` starts PX4, the agent, the clock bridge and every node in
one go, each node as its own process. Two things to change before debugging:

- **Debug build.** uavlib-ros2's `pixi run ros2-build` builds `Release`; rebuild
  with `-DCMAKE_BUILD_TYPE=Debug` as in [setup step 4](setup-px4.md#4-uavlib-ros2-in-debug).
- **Log level.** Every node gets `--log-level WARN` in the launch file, which
  hides the lines you want first: `first odometry received`, `first reference
  received`, and `offboard_arm`'s `PX4 status: nav_state 4->14 ...`. Change the
  node's `arguments` to `INFO` while debugging.

Then pick the method from [Launch files and attach](launch-attach.md):

| Bug shows up | Method |
| --- | --- |
| In flight (wrong command, drift) | Attach to the running node: nvim-dap **Attach to process**, `position_pid_node` |
| At startup (constructor, parameters) | `prefix=["gdbserver localhost:3000"]` on that `Node(...)` and connect |
| As a crash | `prefix=["gdb -batch -ex run -ex bt --args"]`, backtrace in the launch output |

Attaching to a process gdb did not start needs `ptrace_scope` 0 or `sudo`
(see the note on the attach page).

## 2. A breakpoint is an offboard-loss failsafe

`position_pid` streams `OffboardControlMode` from a 100 ms timer and
`VehicleRatesSetpoint` from its 50 Hz control loop. When the debugger stops the
process, both streams stop. PX4 does not know about the debugger:

1. Commander's offboard check marks the signal lost once the last
   `OffboardControlMode` is older than `COM_OF_LOSS_T`
   (`src/modules/commander/HealthAndArmingChecks/checks/offboardCheck.cpp:49`).
   The v1.18 default is **1.0 s**.
2. PX4 picks a fallback mode. `COM_OBL_RC_ACT` defaults to **0, Position
   mode**, but Position mode needs a manual control input, and SITL has none.
   PX4 walks down Position → Altitude → Stabilized, none of which can run, and
   ends in **Return** (`nav_state` 5, `AUTO_RTL`):
   `src/modules/commander/failsafe/failsafe.cpp:722-758`. The x500 starts to
   climb and fly home under PX4's control.
3. PX4 does not overwrite what you asked for: `nav_state_user_intention` stays
   `14`, and the fallback is computed again on every update. When you continue,
   `OffboardControlMode` is fresh again, the fallback disappears, and PX4 goes
   **back to Offboard on its own**. Your controller then resumes from wherever
   Return mode left the aircraft, with an integrator that saw none of it.

So a stop does not end the flight, it hands the aircraft to Return mode for as
long as you sit on the breakpoint. On real hardware with an RC link, the same
stop gives Position mode instead.

You can see the same thing without a debugger. `SIGSTOP` freezes a process the
way a breakpoint does. In one shell, watch the mode:

```sh
ros2 topic echo --field nav_state /fmu/out/vehicle_status_v4 2>&1 | tee $WS/logs/nav-state.log
```

In another, freeze the controller for 3 s, then let it go:

```sh
kill -STOP $(pgrep -f position_pid_node) && sleep 3 && kill -CONT $(pgrep -f position_pid_node)
```

From uavlib's PID stack hovering at 2 m on PX4 v1.18 SITL:

```text
$ kill -STOP 378336 && sleep 3 && kill -CONT 378336
nav_state 14
nav_state 5
nav_state 14
```

`ros2 topic echo` buffers its output when piped, so add wall-clock times from
the PX4 side if you need them (`px4-listener vehicle_status` in the PX4 build's
`rootfs`).

Three ways out, from least to most invasive:

- **Pause the simulation** while stopped. PX4 SITL builds with the lockstep
  scheduler (`boards/px4/sitl/sitl.cmake:12`) and sets its monotonic clock from
  every Gazebo clock message (`src/modules/simulation/gz_bridge/GZBridge.cpp:355`).
  Pause Gazebo and PX4's clock stops with it: no timeout, no failsafe, nothing
  drifts. [px4-gz.nvim](https://github.com/riccardo-enr/px4-gz.nvim) does this
  on every nvim-dap stop and resumes on continue; by hand:

    ```sh
    gz service -s /world/default/control --reqtype gz.msgs.WorldControl --reptype gz.msgs.Boolean --timeout 2000 --req 'pause: true'
    ```

    In plain gdb, `source tools/gdb/pause-gz.gdb` does the same with a
    `hook-stop` that pauses Gazebo and a `hook-continue` that resumes it.

- **Use a log point** instead of a breakpoint: nvim-dap logs the expression and
  does not stop the process.
- **Raise `COM_OF_LOSS_T`** (up to 60 s) in the PX4 shell for the session:
  `param set COM_OF_LOSS_T 30`. The sim keeps running, so the state you inspect
  is still stale by the time you continue.

The clip below shows the first way out next to doing nothing.
uavlib's vanilla MPPI is flying the figure-eight at 2 m. gdb is attached to
the Release `position_mppi_node` and stops it with `break rcl_publish`, so no
Debug build is needed. You can set the breakpoint while the node runs:
`continue &` keeps the gdb prompt free.

<video controls muted playsinline width="100%" src="img/gazebo-breakpoint.mp4"></video>

1. **Gazebo keeps running.** One second after the hit, PX4 switches to
   Return and climbs from 2 m to about 7 m. On `continue`, PX4 goes back to
   Offboard, and MPPI dives at 2.1 m/s and undershoots to 1.2 to 1.5 m before
   it settles at 2 m again.
2. **`pause-gz.gdb` sourced.** The hit pauses Gazebo, and PX4's clock stops
   with it: `nav_state` stays 14 and the altitude stays at 2.00 m for the whole
   10 s stop.

The Gazebo walkthrough
([#3](https://github.com/riccardo-enr/ros-debug-ws/issues/3)) uses the first
one.

## 3. Bugs that fail silently

None of these raises an error in the node. Each has a one-line check.

### Versioned topic names

PX4 v1.16 added message versioning. A message with `MESSAGE_VERSION` above 0 is
published as `<topic>_v<N>`. In v1.18 `VehicleStatus` is version **4** (it was 1
in v1.17), `VehicleLocalPosition` is 1, and `VehicleOdometry` is 0 (no suffix).
A node that still subscribes to the old name connects to nothing:

```text
$ ros2 topic list | grep vehicle_status
/fmu/out/vehicle_status_v4
/fmu/out/vtol_vehicle_status

$ timeout 5 ros2 topic echo --once /fmu/out/vehicle_status_v1
WARNING: topic [/fmu/out/vehicle_status_v1] does not appear to be published yet
Could not determine the type for the passed topic
```

The version of each message is the `MESSAGE_VERSION` constant in
`PX4-Autopilot/msg/versioned/<Name>.msg`.

### Message definitions that do not match the firmware

`px4_msgs` must carry the same `.msg` files the firmware was built with. The
setup uses one shared underlay on `release/1.18` and a PX4 tree on the same
branch. uavlib-ros2 checks it with `test_px4_msgs.py`, which compares every
message it uses byte for byte. Against a v1.17 PX4 tree:

```text
FAILED src/uavlib_bringup/test/test_px4_msgs.py::test_msg_matches_firmware[VehicleThrustSetpoint]
6 failed, 6 passed in 0.03s
```

### QoS: PX4 is best effort

PX4's endpoints are `BEST_EFFORT`. A `RELIABLE` subscriber, the rclcpp default
for `rclcpp::QoS(10)`, never matches. `ros2 topic echo` at least warns:

```text
$ timeout 5 ros2 topic echo --once --qos-reliability reliable /fmu/out/vehicle_odometry
[WARN] [_ros2cli_295817]: New publisher discovered on topic '/fmu/out/vehicle_odometry',
offering incompatible QoS. No messages will be received from it. Last incompatible policy: RELIABILITY
```

A node only gets that warning if it registers a QoS event callback. Check the
endpoints instead:

```text
$ ros2 topic info -v /fmu/out/vehicle_odometry
Node name: _CREATED_BY_BARE_DDS_APP_
Endpoint type: PUBLISHER
  Reliability: BEST_EFFORT
...
Node name: position_pid
Endpoint type: SUBSCRIPTION
  Reliability: BEST_EFFORT
```

uavlib-ros2 builds every PX4 endpoint from one helper, `px4_qos()` in
`include/uavlib_ros2/utils/px4_qos.hpp`, so the setting lives in one place.

### Timestamps: microseconds, and two clocks

PX4 timestamps are `uint64` microseconds. With `UXRCE_DDS_SYNCT=1` (default)
the client measures the offset to the agent's system clock, so outgoing
timestamps are in system time, while the ROS nodes run on Gazebo's `/clock`
(`use_sim_time` is forced on by the launch file):

```text
$ ros2 topic echo --once --field timestamp /fmu/out/vehicle_odometry
1796576652889793
$ ros2 topic echo --once /clock
clock:
  sec: 56
  nanosec: 256000000
```

Comparing a PX4 timestamp with `now()` in a node mixes these two clocks.
`offboard_arm` avoids it by timing freshness with the arrival time
(`now()` in the callback), not `msg->timestamp`.

On incoming messages PX4 does not reject a timestamp in the wrong time base.
The generated deserializer
(`build/px4_sitl_default/uORB/ucdr/offboard_control_mode.h:92-93`) maps `0` to
PX4's current time, and otherwise subtracts the measured offset and caps the
result at PX4's current time. A wrong stamp therefore never shows as an error;
at most it makes a setpoint look older than it is, which feeds straight into
the `COM_OF_LOSS_T` check above. Stamping `0` lets PX4 stamp on arrival.

### Frames: NED and FRD

PX4 is north-east-down in the world and forward-right-down in the body. ROS is
east-north-up and forward-left-up (REP 103). uavlib-ros2 works natively in
NED/FRD and converts nothing, so values read in the debugger are PX4's: `z`
grows **downwards**, and a climbing drone has negative `z` and negative `vz`.
The same holds for commands: `position_pid` sends collective thrust as
`thrust_body[2] = -thrust` (negative is up in FRD).

The x500 hovering 2 m above the ground, in offboard:

```text
$ ros2 topic echo --once --field position /fmu/out/vehicle_odometry
[ 1.0879718  0.890242  -2.0522766]
```

A node that mixes the conventions does not crash; the aircraft flies the wrong
way. The Gazebo walkthrough
([#3](https://github.com/riccardo-enr/ros-debug-ws/issues/3)) debugs exactly
that.

## 4. Debugging PX4 itself

To step into a PX4 module, attach gdb to the SITL binary. Its path is printed
by the launch as the `px4.py run` command, `build/px4_sitl_default/bin/px4`:

```sh
gdb -p $(pgrep -f px4_sitl_default/bin/px4) -ex 'handle SIGCONT noprint nostop' 2>&1 | tee $WS/logs/gdb-px4.log
```

As with any attach, this needs `ptrace_scope` 0 or `sudo`. PX4's work queues
use `SIGCONT` internally; without the `handle` line gdb stops
on it constantly (PX4 docs,
[Simulation Debugging](https://docs.px4.io/main/en/debug/simulation_debugging.html)).

PX4 follows Gazebo's clock, not the other way round
(`GZBridge.cpp:355`). Stopping PX4 does not stop Gazebo: the motors keep their
last command while you step. Pause Gazebo first, as in
[section 2](#2-a-breakpoint-is-an-offboard-loss-failsafe).
