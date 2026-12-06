# ros-debug-ws

Debugging ROS 2 Jazzy C++ nodes in Neovim with nvim-dap and gdb (cpptools
adapter). The same debug session can also be driven by an AI coding agent over
Neovim's RPC socket.

**Docs:** <https://riccardo-enr.github.io/ros-debug-ws/>

The workspace ships one test package, `crash_demo`, whose `crash_node` segfaults
on its 5th timer tick (a `nullptr` sensor read). Every page in the docs uses it
as the example.

## Quick start

Ubuntu 24.04 with ROS 2 Jazzy and gdb (`sudo apt install ros-jazzy-desktop
ros-dev-tools gdb`). Other distros: see [Setup](docs/setup.md) for distrobox.

```sh
source /opt/ros/jazzy/setup.bash
colcon build --packages-select crash_demo --cmake-args -DCMAKE_BUILD_TYPE=Debug -DCMAKE_EXPORT_COMPILE_COMMANDS=ON
source install/setup.bash
ros2 run crash_demo crash_node   # crashes on tick 5
```

Then follow the [walkthrough](docs/walkthrough.md) or the
[nvim-dap page](docs/nvim-dap.md).

## Layout

| Path                | What                                        |
| ------------------- | ------------------------------------------- |
| `src/crash_demo/`   | ROS 2 package with the planted bug          |
| `docs/`             | Zensical site, published to GitHub Pages    |
| `tools/`            | Script that renders the session screenshots |

Docs locally: `pixi run docs`.
