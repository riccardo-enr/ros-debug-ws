# Troubleshooting

Errors hit while setting this up, with the verified cause.

## `gdb: command not found`

gdb is not installed where ROS runs. Native Ubuntu: `sudo apt install gdb`.
distrobox: add gdb to the image (see [Setup](setup.md)), or install it in the
running box until it is recreated:

```sh
distrobox enter ros2 -- sudo apt-get install -y gdb
```

## `No stopped threads. Cannot move`

A step key (`F10`/`F11`/`F12`) was pressed while the program was running (the
toolbar shows ⏸). Steps only work when stopped. Set a breakpoint first, or
pause with the toolbar button.

## Breakpoint gone after restarting Neovim

nvim-dap keeps breakpoints in memory per Neovim instance. Set them again after
a restart.

## Why cpptools and not gdb's built-in DAP server

gdb 14+ has its own DAP server (`gdb -i dap`), which nvim-dap can use with no
extra install. This repo started with it and dropped it, because with gdb 15
(Ubuntu 24.04) on ROS 2 nodes:

- **`notStopped` errors on every start.** gdb's `launch` request runs the
  program at once (`exec_and_expect_stop("run")` in gdb's `dap/launch.py`)
  instead of waiting for `configurationDone`, so nvim-dap's
  `setExceptionBreakpoints` and `configurationDone` hit a running process.
  Breakpoints still worked.
- **`Frame is invalid.` for every expression.** Watches, `<leader>De` and
  `p ...` in the `dap>` console failed while stopped, and expanding `this` in
  Scopes failed in the `unordered_map` printer. These requests select a frame
  object gdb stored at the stop (`dap/frames.py`), which is no longer valid by
  then. What invalidates it was not pinned down; ROS 2 nodes are
  multi-threaded, so a thread switch is the likely trigger.

cpptools drives gdb through the MI interface instead. With it, on the same
node, watches, eval and the REPL return values and the `notStopped` errors are
gone. Revisit the built-in server when gdb 16+ is available.

## clangd: `'rclcpp/rclcpp.hpp' file not found`

clangd has no compile commands, or runs on the host where `/opt/ros` does not
exist. Build with `-DCMAKE_EXPORT_COMPILE_COMMANDS=ON`, keep the
`compile_commands.json` symlink at the repo root, and with distrobox run
Neovim inside the box.

## Debuginfod question on every gdb start

```text
Enable debuginfod for this session? (y or [n])
```

Add `set debuginfod enabled off` to `~/.gdbinit`. The nvim-dap config already
passes it.
