# gdb in the terminal

The fallback when Neovim is not around (SSH into a robot, a quick backtrace).
For the agent version see [Crash triage with batch gdb](ai-crash-triage.md).

## Run a node under gdb

`ros2 run --prefix` puts a command in front of the node executable:

```sh
ros2 run --prefix 'gdb -ex run --args' crash_demo crash_node
```

`-ex run` starts the program at once. `--args` passes everything after the
executable to it, so ROS arguments still work:

```sh
ros2 run --prefix 'gdb -ex run --args' crash_demo crash_node --ros-args -p use_sim_time:=true
```

When it crashes, gdb stops and gives a prompt.

## Commands that matter

| Command | Does |
|---|---|
| `bt` | Backtrace of the crashing thread |
| `thread apply all bt` | Backtrace of every thread (executors, DDS) |
| `frame N` / `up` / `down` | Move between stack frames |
| `info locals` / `info args` | Variables of the current frame |
| `p expr` | Print an expression, e.g. `p *this`, `p name` |
| `break file.cpp:39` | Breakpoint |
| `break file.cpp:39 if count_ == 5` | Conditional breakpoint |
| `set breakpoint pending on` | Allow breakpoints in shared libraries not loaded yet |
| `c` / `n` / `s` / `finish` | Continue, next, step into, step out |

## Tips

- gdb may ask about debuginfod on every start. Silence it with
  `set debuginfod enabled off` in `~/.gdbinit`.
- `gdb -tui` gives a source window in the terminal.
- `set print pretty on` makes structs and STL containers readable.
