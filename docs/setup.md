# Setup

You need ROS 2 Jazzy, gdb, colcon, and for the visual session Neovim 0.10+
with the cpptools debug adapter (`:MasonInstall cpptools`, see
[nvim-dap](nvim-dap.md#config)). Pick the tab that matches the
machine.

=== "Ubuntu 24.04 (native)"

    ROS 2 Jazzy targets Ubuntu 24.04, so install everything directly. With the
    ROS 2 apt repository already set up
    ([install guide](https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html)):

    ```sh
    sudo apt install ros-jazzy-desktop ros-dev-tools gdb
    ```

    Ubuntu 24.04 ships gdb 15.1. Source ROS in every shell you debug from:

    ```sh
    source /opt/ros/jazzy/setup.bash
    ```

    Ubuntu's apt Neovim (0.9) is too old for current nvim-dap; use the
    [release tarball](https://github.com/neovim/neovim/releases) or the
    `neovim` snap.

=== "distrobox (any distro)"

    On a host that is not Ubuntu 24.04 (Arch, Fedora, an older Ubuntu), run
    ROS in an Ubuntu 24.04 container. `$HOME` is shared, so the repo and the
    Neovim config are the same files inside and outside.

    Start from an image with ROS preinstalled and add gdb, either in your own
    Containerfile:

    ```dockerfile
    FROM docker.io/osrf/ros:jazzy-desktop-full
    RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        ros-dev-tools gdb sudo && rm -rf /var/lib/apt/lists/*
    ```

    ```sh
    podman build -t ros2-jazzy . 2>&1 | tee build-ros2-jazzy.log
    ```

    ```sh
    distrobox create -n ros2 -i localhost/ros2-jazzy:latest
    ```

    or, for an existing box, `distrobox enter ros2 -- sudo apt-get install -y gdb`
    (lost when the box is recreated).

    Prefix any command on these pages with the box, e.g.:

    ```sh
    distrobox enter ros2 -- bash -lc 'cd $WS && source /opt/ros/jazzy/setup.bash && <command>'
    ```

    Run Neovim **inside** the box too: gdb must be the container's, and clangd
    needs `/opt/ros`, which only exists there.

Check the gdb version:

```sh
gdb --version
```

## Debug build

gdb needs debug symbols and unoptimized code to map instructions to lines and
show local variables:

```sh
cd $WS && colcon build --packages-select crash_demo --cmake-args -DCMAKE_BUILD_TYPE=Debug -DCMAKE_EXPORT_COMPILE_COMMANDS=ON 2>&1 | tee logs/build-crash-demo.log
```

`RelWithDebInfo` also works, but expect `<optimized out>` variables and jumpy
stepping.

`CMAKE_EXPORT_COMPILE_COMMANDS=ON` writes `build/crash_demo/compile_commands.json`. Link
it at the repo root so clangd finds the ROS headers:

```sh
ln -sf $WS/build/crash_demo/compile_commands.json $WS/compile_commands.json
```

## The test node

`src/crash_demo/src/crash_node.cpp`:

- Registers `gps` and `baro` in `sensors_`, a map of raw pointers.
- A 200 ms timer calls `tick()`. Ticks 1-4 sample `gps`, tick 5 samples `imu`.
- `sample()` does `Sensor *s = sensors_[name];` (line 39). For `imu` this
  default-inserts `nullptr`, and `s->read()` (line 40) segfaults in
  `Sensor::read` (line 17).

## Agent permissions

The agent needs to run `colcon`, `gdb`, `ros2` and, for the live session,
`nvim --server`. In Claude Code, allow these in the project's
`.claude/settings.json` so it does not ask every time. With distrobox, the
agent runs on the host and wraps each command in `distrobox enter`.
