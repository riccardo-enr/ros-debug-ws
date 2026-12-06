"""Before/after plots for docs/walkthrough-px4.md, from PX4 SITL ulogs.

Run with an env that has matplotlib and pyulog, e.g. uavlib-ros2's:
  pixi run --manifest-path ~/code/uavlib-ros2/pixi.toml python tools/plot_mppi_flights.py \
      ALT_BEFORE.ulg ALT_AFTER.ulg YAW_BEFORE.ulg YAW_AFTER.ulg
Writes docs/img/mppi-altitude.svg and docs/img/mppi-yaw.svg.
"""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from pyulog import ULog

IMG = Path(__file__).resolve().parent.parent / "docs" / "img"
WINDOW_S = 100.0  # last 100 s of each flight = the tracking window


def load(path):
    lp = next(d.data for d in ULog(path, ["vehicle_local_position"]).data_list)
    t = lp["timestamp"] / 1e6
    m = t > t[-1] - WINDOW_S
    return {k: lp[k][m] for k in ("z", "vx", "vy", "heading")} | {"t": t[m] - t[m][0]}


def deg_wrap(a):
    return np.degrees((a + np.pi) % (2 * np.pi) - np.pi)


def altitude(before, after):
    fig, ax = plt.subplots(figsize=(8, 3.2))
    ax.axhline(2.0, color="0.4", ls="--", lw=1, label="reference 2.00 m")
    ax.plot(before["t"], -before["z"], label="thrust_max_n 34.19 N (before)")
    ax.plot(after["t"], -after["z"], label="thrust_max_n 38.08 N (after)")
    ax.set(xlabel="time in tracking window [s]", ylabel="altitude [m]", ylim=(1.8, 2.4))
    ax.set_title("Vanilla MPPI, bench_tuned gains: altitude on the figure-eight")
    ax.legend(loc="lower right", fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(IMG / "mppi-altitude.svg")


def yaw(before, after):
    fig, axes = plt.subplots(2, 1, figsize=(8, 5), sharex=True)
    for ax, d, name in ((axes[0], before, "before"), (axes[1], after, "after yaw reweight")):
        ax.plot(
            d["t"],
            deg_wrap(np.arctan2(d["vy"], d["vx"])),
            ".",
            ms=1.5,
            color="0.5",
            label="velocity heading (reference)",
        )
        ax.plot(d["t"], deg_wrap(d["heading"]), ".", ms=1.5, label="aircraft yaw")
        ax.set(ylabel="yaw [deg]", ylim=(-185, 185), yticks=[-180, -90, 0, 90, 180])
        ax.set_title(f"Vanilla MPPI, {name}", fontsize=10)
        ax.grid(alpha=0.3)
    axes[1].set_xlabel("time in tracking window [s]")
    axes[0].legend(loc="lower center", bbox_to_anchor=(0.5, 1.12), ncol=2, fontsize=8, markerscale=6, frameon=False)
    fig.tight_layout()
    fig.savefig(IMG / "mppi-yaw.svg")


if __name__ == "__main__":
    alt_before, alt_after, yaw_before, yaw_after = (load(p) for p in sys.argv[1:5])
    altitude(alt_before, alt_after)
    yaw(yaw_before, yaw_after)
    print(IMG / "mppi-altitude.svg", IMG / "mppi-yaw.svg", sep="\n")
