# Troubleshooting

Errors hit while setting this up, with the verified cause.

## `gdb: command not found`

gdb is not installed where ROS runs. Native Ubuntu: `sudo apt install gdb`.
distrobox: add gdb to the image (see [Setup](setup.md)), or install it in the
running box until it is recreated:

```sh
distrobox enter ros2 -- sudo apt-get install -y gdb
```

## `notStopped` popups on every start

```text
Error setting exception breakpoints: notStopped
notStopped
```

**Cause:** gdb 15's DAP `launch` request runs the program immediately
(`exec_and_expect_stop("run")` in gdb's `dap/launch.py`) instead of waiting for
`configurationDone`. nvim-dap then sends `setExceptionBreakpoints` and
`configurationDone` to a running process, and gdb rejects both.

**Impact:** none in practice. `setBreakpoints` is accepted while running, and
the line 39 breakpoint was hit in every test. Breakpoints in static
initializers before `main` could be missed.

**Fix:** `dap.lua` filters messages containing `notStopped`. Remove the filter
once your gdb is 16 or newer.

## `No stopped threads. Cannot move`

A step key (`F10`/`F11`/`F12`) was pressed while the program was running (the
toolbar shows ⏸). Steps only work when stopped. Set a breakpoint first, or
pause with the toolbar button.

## Breakpoint gone after restarting Neovim

nvim-dap keeps breakpoints in memory per Neovim instance. Set them again after
a restart.

## `Frame is invalid` on evaluate

Seen when sending a DAP `evaluate` request from outside Neovim while the
session had moved on; the panes (`scopes`/`variables`) read values fine. If
`<leader>De` shows it while stopped, use the variables or watches pane instead.

## clangd: `'rclcpp/rclcpp.hpp' file not found`

clangd has no compile commands, or runs on the host where `/opt/ros` does not
exist. Build with `-DCMAKE_EXPORT_COMPILE_COMMANDS=ON`, keep the
`compile_commands.json` symlink at the repo root, and with distrobox run
Neovim inside the box.

## Debuginfod question on every gdb start

```text
Enable debuginfod for this session? (y or [n])
```

Add `set debuginfod enabled off` to `~/.gdbinit`. The nvim-dap adapter already
passes it.
