# Launch files and attach

`ros2 launch` starts nodes as child processes without a terminal, so an
interactive gdb inside a launch file does not work well
([launch_ros #165](https://github.com/ros2/launch_ros/issues/165)). Three ways
around it, from simplest:

```mermaid
flowchart TD
  A[Node started by ros2 launch] --> B{Need to stop<br/>before the bug?}
  B -- "no, it crashes later" --> C[Attach to the running PID<br/>nvim: Attach to process]
  B -- "yes, bug at startup" --> D[prefix = gdbserver<br/>connect from gdb / nvim]
  A --> E[Just want a backtrace] --> F["prefix = gdb -batch -ex run -ex bt"]
```

## 1. Backtrace from a launch file

Wrap the node in batch gdb; the backtrace lands in the launch output:

```python
Node(
    package="crash_demo",
    executable="crash_node",
    prefix=["gdb -batch -ex run -ex bt --args"],
    output="screen",
)
```

The ROS 2 and Nav2 guides use `prefix=["xterm -e gdb -ex run --args"]` for an
interactive gdb in its own window; it needs `xterm` in the container.

## 2. Attach to a running node

Start the launch file normally, then in Neovim `F5` → **Attach to process
(gdb)** and pick the node. In the terminal:

```sh
gdb -p $(pgrep -f crash_node)
```

!!! note "ptrace permissions"
    Attaching to a process that is not your child needs
    `kernel.yama.ptrace_scope = 0` (`cat /proc/sys/kernel/yama/ptrace_scope`).
    Ubuntu and Arch default to 1. Running gdb with `sudo` also works. With
    distrobox the setting is the host kernel's.

Attach only helps if the bug happens after you attach: `crash_node` crashes
about one second after start, which is too fast to attach by hand.

## 3. gdbserver (stop at startup)

The node waits for a debugger before running:

```python
Node(
    package="crash_demo",
    executable="crash_node",
    prefix=["gdbserver localhost:3000"],
    output="screen",
)
```

Connect from the terminal:

```sh
gdb install/crash_demo/lib/crash_demo/crash_node -ex "target remote localhost:3000"
```

!!! warning "Not tested yet in this repo"
    `gdbserver` is a separate Ubuntu package (`sudo apt install gdbserver`),
    and the `dap.lua` on the nvim-dap page has no remote-attach configuration. This section follows the
    ros2_control and Nav2 guides; verify before relying on it.
