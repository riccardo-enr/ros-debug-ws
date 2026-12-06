"""gdb log point for uavlib-ros2's position_mppi_node.

Source it from gdb (see docs/walkthrough-px4.md). It sets a breakpoint on the
line that turns the solver's thrust into a PX4 throttle and, every EVERY-th
solve, prints the first control u0 = [c, wx, wy, wz] next to the state and the
stage-0 reference. stop() returns False, so the node never stops: no
offboard-loss failsafe, no Gazebo pause needed.
"""

import math

import gdb

LINE = "position_mppi_node.cpp:515"  # const double t_norm = thrustToThrottle(u0[0] * mass_, ...)
EVERY = 50  # solves; 50 = once per second at 50 Hz


def yaw_deg(w, x, y, z):
    return math.degrees(math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))


class LogPoint(gdb.Breakpoint):
    n = 0

    def stop(self):
        LogPoint.n += 1
        if LogPoint.n % EVERY:
            return False
        f = gdb.selected_frame()
        u0 = f.read_var("u0")["_M_elems"]  # std::array<double, 4>
        x0 = f.read_var("x0")  # double[13]: p(3) v(3) q(4, w first) w(3), NED
        ref = f.read_var("traj")["_M_impl"]["_M_start"][0]["_M_elems"]  # p(3) q(4) v(3)
        yaw = yaw_deg(*(float(x0[i]) for i in range(6, 10)))
        yaw_ref = math.degrees(2 * math.atan2(float(ref[6]), float(ref[3])))
        print(
            f"[logpoint] n={LogPoint.n} c={float(u0[0]):.3f} (g=9.807) wz={float(u0[3]):+.3f}"
            f" alt={-float(x0[2]):.3f} zref={-float(ref[2]):.2f}"
            f" yaw={yaw:+.1f} yaw_ref={yaw_ref:+.1f}",
            flush=True,
        )
        return False


LogPoint(LINE)
