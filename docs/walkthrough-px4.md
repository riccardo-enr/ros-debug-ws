# Walkthrough: MPPI in Gazebo

A real debugging session on
[uavlib-ros2](https://github.com/riccardo-enr/uavlib-ros2)'s vanilla
`position_mppi` controller, flying the figure-eight on PX4 v1.18 SITL in
Gazebo Harmonic. Nothing crashes, but the controller misbehaves in two ways:

1. it flies **0.28 m too high**, steadily;
2. it **ignores the heading reference**: yaw error 105-114° RMS.

Same steps as the [crash_node walkthrough](walkthrough.md), with one change:
the node controls an aircraft, so stopping it has consequences
([Debugging nodes with PX4](px4-debugging.md#2-a-breakpoint-is-an-offboard-loss-failsafe)).
The main tool here is a **log point**: a breakpoint that prints and continues.

```mermaid
flowchart LR
  R[1. Reproduce] --> M[2. Measure the flight log]
  M --> H[3. Hypothesis as predictions]
  H --> C[4. Confirm with gdb log points]
  C --> F[5. Fix]
  F --> V[6. Verify in SITL]
  V -. second symptom .-> M
```

Assumes the [PX4 setup](setup-px4.md) is done. Try to answer each
**question** before opening it.

## 0. The pieces

```mermaid
flowchart LR
  ref[lemniscate_setpoint_publisher] -- "~/trajectory (Path, 41 poses,<br/>yaw = velocity heading)" --> mppi[position_mppi<br/>GPU MPPI, 50 Hz]
  mppi -- "u0 = [c, wx, wy, wz]<br/>c: thrust in m/s^2" --> thr["thrustToThrottle()<br/>throttle = sqrt(c·m / thrust_max_n)"]
  thr -- "/fmu/in/vehicle_rates_setpoint" --> px4[PX4 rate controller]
  px4 --> gz[Gazebo x500]
```

Each solve rolls out 4096 control sequences through a quadrotor model and
averages them, weighted by `exp(-cost / temperature)`. The cost penalizes
position, velocity and attitude error against the reference, and control away
from hover `u_hover = [g, 0, 0, 0]`. The first control `u0` is sent to PX4.

The parameter files as they were before the fixes ship with this repo, in
`patches/uavlib-ros2/`:

| File | What it is |
|---|---|
| `position_mppi.before.yaml` | the committed defaults before the fixes |
| `position_mppi.bench_tuned.before.yaml` | a gain set tuned on an offline GPU bench; shows the offset most clearly |

## 1. Reproduce

uavlib-ros2's `bench.py` flies one controller through takeoff and 120 s of
figure-eight, and scores the run:

```sh
cd ~/code/uavlib-ros2 && pixi run bench --controllers mppi --backends gazebo --retries 0 --duration 120.0 --settle 20.0 --mppi-params $WS/patches/uavlib-ros2/position_mppi.bench_tuned.before.yaml --out bench/mppi-before 2>&1 | tee $WS/logs/bench-mppi-before.log
```

PX4 needs about 80 s to arm (the EKF gate), so one run takes about 4 min.

!!! warning "bench.py kills by name"
    On exit, `bench.py` SIGKILLs every process whose command line contains
    `position_`, `px4.py`, `bringup.launch` and similar. Do not run a second
    simulation while it runs, and keep those strings out of the shell that
    launches it.

The summary line, PX4 v1.18, 2026-12-06:

```text
cell          rmse     xy      z     yaw   tilt   alt   alt std
mppi/gazebo  0.311  0.139  0.278  113.7    4.2  2.28    0.009
```

The target altitude is 2.00 m. The aircraft holds **2.28 m**, with a standard
deviation of 9 mm: a steady offset, not oscillation. Yaw error is 114° RMS.

## 2. Measure the flight log

Before touching a debugger, look at what PX4 logged. Every SITL flight writes
a ulog in `$PX4_AUTOPILOT/build/px4_sitl_default/rootfs/log/`. The throttle
MPPI commands is `-vehicle_rates_setpoint.thrust_body[2]`. Over the last 100 s
of six flights from the same day:

| Flight | Altitude | Throttle (mean) |
|---|---|---|
| pid | 2.060 m | 0.729 |
| ilqr | 2.022 m | 0.725 |
| mppi, `position_mppi.before.yaml` | 2.035 m | 0.729 |
| mppi, `bench_tuned.before` | **2.278 m** | 0.729 |
| mppi, `bench_tuned.before`, 2nd flight | **2.272 m** | 0.729 |

??? question "Every controller, good or bad, flies at throttle 0.729. What does that tell you?"
    0.729 is the throttle the x500 needs to hover, so any controller holding
    altitude ends up there. What differs is the thrust MPPI's model
    associates with 0.729.

MPPI computes thrust in its own units (`c`, m/s²) and converts:

```cpp
// include/uavlib_ros2/utils/normalize.hpp
return std::sqrt(thrust_n / thrust_max_total_n);   // throttle
```

With `mass` 2.0643 kg and `thrust_max_n` 34.19 N, the model's hover throttle is

$$
\sqrt{\frac{m g}{T_{max}}} = \sqrt{\frac{2.0643 \cdot 9.807}{34.19}} = 0.770 .
$$

The real hover is 0.729. Inverting, throttle 0.729 is

$$
c = \frac{0.729^2 \cdot 34.19}{2.0643} = 8.80\ \mathrm{m/s^2}
$$

in the model, about 1 m/s² below `g`.

## 3. Hypothesis as predictions

**Hypothesis:** the model's thrust scale is 10 % off. To hold altitude, MPPI
must command `c ≈ 8.8`, but its cost pulls `u0[0]` toward `u_hover = g = 9.807`.
The only thing that pays for staying away from `g` is position error, so the
aircraft settles where the two balance: above the target.

??? question "Why would bench_tuned need a much larger error than the defaults?"
    MPPI's selectivity is the cost scale against `temperature`.
    `bench_tuned` has `q_pos` 1622 against `temperature` 50 (ratio 32); the
    defaults have 591 against 0.1 (ratio 5900). At a ratio of 32 the
    `exp(-cost/temperature)` weights are nearly uniform: MPPI averages its
    noise instead of picking the samples that descend, and needs a much larger
    error before the average moves. A comment in uavlib-ros2's
    `test/mppi_eval.cpp` warns about exactly this region.

Predictions you can check:

1. In flight, `u0[0]` sits near **8.8**, not 9.807.
2. At the same time the state altitude is about **2.28 m**, against a reference
   of 2.00 m.
3. Raising `thrust_max_n` so the model hovers at 0.729
   (`2.0643 · 9.807 / 0.729² = 38.1 N`) removes the offset **without changing
   the throttle**.

??? question "Why did the offline GPU bench never show this?"
    Its plant uses the same thrust model as the solver. A model error the
    plant shares is invisible.

## 4. Confirm with gdb log points

Predictions 1 and 2 are values inside `controlLoop()` in flight. A normal
breakpoint there stops the node; PX4 loses offboard setpoints after 1 s and
switches to Return mode. Two ways around it:

- **Log point:** a breakpoint that prints and continues. The node never stops.
- **Pause the simulation** while stopped:
  [px4-gz.nvim](https://github.com/riccardo-enr/px4-gz.nvim) does it on every
  nvim-dap stop, or by hand with `gz service ... 'pause: true'`
  ([details](px4-debugging.md#2-a-breakpoint-is-an-offboard-loss-failsafe)).
  PX4 and every node on `/clock` freeze with Gazebo.

A log point is enough here. `tools/gdb/mppi_logpoint.py` breaks on the line
that converts thrust to throttle:

```cpp linenums="515"
  const double t_norm = thrustToThrottle(u0[0] * mass_, thrust_max_n_);
```

and every 50th solve (1 s) prints `u0`, the state and the stage-0 reference,
then returns `False`, so gdb continues at once. The line number is for
uavlib-ros2 at the time of writing; check it with `grep -n thrustToThrottle`.

Build uavlib-ros2 in Debug first ([setup step 4](setup-px4.md#4-uavlib-ros2-in-debug)),
or gdb shows `<optimized out>`. Then launch under gdb, with the prefix applied
only to the MPPI node:

```sh
cd ~/code/uavlib-ros2 && source install/setup.bash && ros2 launch uavlib_bringup bringup.launch.py controller:=mppi mppi_params_file:=$WS/patches/uavlib-ros2/position_mppi.bench_tuned.before.yaml px4_dir:=$PX4_AUTOPILOT --launch-prefix "gdb -q -batch -x $WS/tools/gdb/mppi.gdb --args" --launch-prefix-filter position_mppi_node 2>&1 | tee $WS/logs/mppi-gdb-logpoint.log
```

`--launch-prefix-filter` is a regex on the executable name: PX4, the agent
and the other nodes start normally. `tools/gdb/mppi.gdb` sets
`breakpoint pending on` (the node's library is not loaded yet when gdb
starts), sources the log point and runs.

Before arming, the aircraft sits on the ground and MPPI asks for full climb:

```text
[logpoint] n=3000 c=16.157 (g=9.807) wz=-0.008 alt=-0.087 zref=2.00 yaw=+90.8 yaw_ref=+90.8
```

In flight, on the figure-eight:

```text
[logpoint] n=4000 c=8.824 (g=9.807) wz=-0.006 alt=2.272 zref=2.00 yaw=+85.3 yaw_ref=+42.8
[logpoint] n=5000 c=8.771 (g=9.807) wz=-0.004 alt=2.285 zref=2.00 yaw=+85.5 yaw_ref=+31.9
[logpoint] n=6000 c=8.822 (g=9.807) wz=-0.006 alt=2.273 zref=2.00 yaw=+85.2 yaw_ref=-65.1
[logpoint] n=7000 c=8.784 (g=9.807) wz=+0.006 alt=2.271 zref=2.00 yaw=+85.2 yaw_ref=-115.0
[logpoint] n=8000 c=8.786 (g=9.807) wz=-0.003 alt=2.293 zref=2.00 yaw=+85.4 yaw_ref=+148.1
```

![gdb log point output: c ≈ 8.8, alt 2.28 m, wz ≈ 0](img/05-mppi-logpoint.svg)

Predictions 1 and 2 hold: `c` stays at 8.77-8.82, the altitude at 2.27-2.29 m.

??? question "Look at the last three columns. What else is wrong?"
    `yaw_ref` sweeps the whole circle (+43°, -65°, +148°), but `yaw` stays at
    85° and the yaw-rate command `wz` never exceeds 0.01 rad/s. MPPI receives
    the heading reference and does not act on it. That is the second symptom,
    [section 7](#7-second-symptom-yaw).

## 5. Fix

Match the model to the aircraft: set `thrust_max_n` to the value that puts
the model's hover at the measured throttle,

$$
T_{max} = \frac{m g}{0.7286^2} = 38.13\ \mathrm{N}.
$$

`c_max` (16.56 m/s², the physical thrust limit) stays. This is a fit to
Gazebo's x500; on hardware, measure the hover throttle again.

## 6. Verify in SITL

The same `bench_tuned` gains, only `thrust_max_n` changed (38.08 N in this
run):

| `bench_tuned`, `thrust_max_n` | Altitude | z RMSE | xy RMSE | Throttle |
|---|---|---|---|---|
| 34.19 N (two flights) | 2.278 / 2.272 m | 0.272 m | 0.139 m | 0.729 |
| 38.08 N | **2.01 m** | **0.013 m** | 0.134 m | 0.729 |

![Altitude over the 100 s tracking window, before and after the thrust_max_n fix](img/mppi-altitude.svg)

Prediction 3 holds: the offset is gone and the throttle did not move. Yaw
error is unchanged at 113°: a separate bug.

## 7. Second symptom: yaw

### Measure

The heading reference is the velocity direction. From the ulogs (last 100 s),
heading error against the velocity heading, and the yaw rate each controller
commanded:

| Flight | Yaw error RMS | max \|commanded yaw rate\| | at the 0.5 rad/s limit |
|---|---|---|---|
| ilqr | 41° | 0.50 rad/s | 97 % of samples |
| mppi_pid | 52° | 0.50 rad/s | 93 % |
| mppi, `position_mppi.before.yaml` | 105° | 0.24 rad/s | 0 % |
| mppi, `bench_tuned`, hover fixed | 114° | 0.02 rad/s | 0 % |

The figure-eight needs up to **1.22 rad/s** of yaw rate (0.62 RMS).

??? question "Is MPPI's yaw error a lag?"
    No. Shifting the measured heading by the best lag (2.5 s) leaves 112° of
    error. A lag would show as a command at its limit; MPPI's yaw command
    hardly moves. iLQR and mppi_pid *are* lagging: they sit on the 0.5 rad/s
    limit 93-97 % of the time.

### Hypothesis

The reference reaches the solver correctly: `handleTrajectory()` packs each
pose's yaw as `[cos(ψ/2), 0, 0, sin(ψ/2)]`, and the cost compares it with the
state attitude (`quadrotor_mg_att_error`). So the cost pulls on yaw, but too
weakly to win sample selection:

- the yaw attitude weight is 1.43, against 591 for position;
- yaw-rate noise of 0.33 rad/s turns the aircraft about 0.04 rad over the
  0.8 s horizon, a tiny cost difference next to the spread from position
  noise, so the yaw noise averages out to about zero;
- even when yaw is tracked, `w_max` caps the yaw rate at 0.5 rad/s, below the
  1.22 rad/s needed.

Predictions: with a much larger yaw weight, more yaw-rate noise and a 1.5 rad/s
limit, the commanded yaw rate reaches about 1.2 rad/s and the yaw error falls
far below the 41° the rate-limited controllers reach.

### Fix and verify

Three values in `position_mppi.yaml`, on top of the hover fix:

| Parameter | Before | After |
|---|---|---|
| `w_max` (yaw) | 0.5 rad/s | 1.5 rad/s |
| `q_att` (yaw) | 1.43 | 100 |
| `control_std` (yaw rate) | 0.33 | 1.0 |

| vanilla MPPI | Yaw RMSE | Position RMSE | Altitude | max \|wz\| |
|---|---|---|---|---|
| `position_mppi.before.yaml` | 105° | 0.118 m | 2.04 m | 0.24 rad/s |
| hover fix + yaw reweight | **1.8°** | **0.078 m** | **2.00 m** | 1.18 rad/s |

![Aircraft yaw against the velocity heading, before and after the yaw reweight](img/mppi-yaw.svg)

Before, the yaw drifts slowly while the reference sweeps the full circle. After,
the heading is tracked with no lag, and position tracking improved too (iLQR,
the best controller before, reaches 0.075 m). This is one flight, and the three
changes were not tested separately.

## Takeaways

| Step | Tool | What it gave |
|---|---|---|
| Reproduce | `bench.py` | Steady +0.28 m altitude, 114° yaw error |
| Measure | ulog, `vehicle_rates_setpoint` | Every controller hovers at throttle 0.729; the model says 0.770 |
| Hypothesis | `normalize.hpp`, the cost | 10 % thrust-scale error, paid for by position error |
| Confirm | gdb log point via `--launch-prefix` | `c ≈ 8.8` at 2.28 m; yaw command ≈ 0 while the reference turns |
| Fix | `thrust_max_n` 38.13 N; yaw weight, noise, limit | Altitude 2.00 m; yaw error 1.8° |

- A steady offset with a controller that has no integrator is usually a model
  error. Check what the plant actually needs (here, the hover throttle)
  before tuning.
- A bench whose plant shares the controller's model cannot find the model's
  errors.
- In a flying stack, prefer log points; when you must stop, pause the
  simulation.
- `--launch-prefix-filter` puts gdb on one node of a large launch file.

The plots come from the flight ulogs, rendered by `tools/plot_mppi_flights.py`
(see its docstring for the command).
