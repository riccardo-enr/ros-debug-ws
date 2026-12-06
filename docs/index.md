# Nvim ROS 2 Debug

Debugging ROS 2 Jazzy C++ nodes in Neovim: breakpoints in the gutter, variables
and call stack in panes, through nvim-dap and gdb (via the cpptools
adapter, the one VS Code uses). No VS Code needed.

Because the debugger is driven over the Debug Adapter Protocol, the same session
can also be driven by an AI coding agent (Claude Code, Codex, ...): it sets
breakpoints, starts the node and reads variables in your Neovim while you watch.

The repo ships a test node, `crash_demo/crash_node`, with a planted bug. On the
5th timer tick it reads a sensor that was never registered. `operator[]` inserts
a `nullptr`, and the dereference segfaults. Every page uses it as the example.

```mermaid
flowchart LR
  human([You]) -- "F5 / F9 / F10, panes" --> nvim
  subgraph nvim[Neovim]
    dap[nvim-dap] --- ui[dap-ui]
  end
  dap -- DAP --> cpp["cpptools"] -- MI --> gdb[gdb] --> node[ROS 2 node<br/>Debug build]
  agent[AI agent] -. "optional: RPC socket" .-> nvim
```

## Pages

**Debugging in Neovim**

| Page                                        | What it covers                                    |
| ------------------------------------------- | ------------------------------------------------- |
| [Setup](setup.md)                           | Ubuntu native or distrobox, gdb, Debug build      |
| [Walkthrough: crash_node](walkthrough.md) | Reproduce, backtrace, hypothesis, confirm, fix, verify |
| [nvim-dap](nvim-dap.md)                     | Config, keys, a full session on `crash_node`      |
| [Launch files and attach](launch-attach.md) | Nodes started by `ros2 launch`, attach, gdbserver |
| [gdb in the terminal](gdb-terminal.md)      | Fallback when Neovim is not around (SSH, robot)   |

**PX4 and Gazebo**

| Page                                     | What it covers                                            |
| ---------------------------------------- | --------------------------------------------------------- |
| [Setup: PX4 SITL and Gazebo](setup-px4.md) | PX4 v1.18, Gazebo Harmonic, XRCE agent, uavlib-ros2 Debug |
| [Debugging nodes with PX4](px4-debugging.md) | Breakpoint = offboard-loss failsafe, silent PX4 bugs, gdb on PX4 |
| [Walkthrough: MPPI in Gazebo](walkthrough-px4.md) | Altitude offset and ignored yaw in uavlib-ros2 MPPI: ulog, gdb log points, fix, verify |

**AI assistance**

| Page                                                | What it covers                                        |
| --------------------------------------------------- | ----------------------------------------------------- |
| [Agent-driven nvim-dap session](ai-live-session.md) | The agent controls your Neovim debug session over RPC |
| [Crash triage with batch gdb](ai-crash-triage.md)   | The agent gets a backtrace and locals without a UI    |
| [Prompts and guardrails](ai-prompts.md)             | What to ask, what to check, failure modes seen        |

## Quick start

```sh
cd $WS && colcon build --packages-select crash_demo --cmake-args -DCMAKE_BUILD_TYPE=Debug -DCMAKE_EXPORT_COMPILE_COMMANDS=ON 2>&1 | tee logs/build-crash-demo.log
```

```sh
cd $WS && source install/setup.bash && nvim --listen /tmp/nvim-debug.sock src/crash_demo/src/crash_node.cpp
```

Line 39, `<leader>DB`, condition `count_ == 5`, then `F5` → **Launch (gdb)** →
append `crash_node` to the program path. `--listen` is only needed if an agent
will drive the session.

## Conventions

- `$WS` is the path of this workspace, e.g. `export WS=~/code/ros/ros-debug-ws`.
- Commands run in a shell where ROS 2 Jazzy is sourced. With distrobox, enter
  the box first (see [Setup](setup.md)).
- Commands write a log under `$WS/logs/` (gitignored), so an agent can read the
  output instead of asking you to paste it.
