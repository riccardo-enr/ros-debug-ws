# Prompts and guardrails

What to ask the agent, what to make it prove, and the failure modes seen while
setting this repo up.

## Prompts that work

**Crash triage**

> `crash_node` segfaults about a second after start. Build it in Debug, run it
> under batch gdb with a backtrace and the caller's locals, log to
> `logs/gdb-crash-node.log`, and tell me the cause with the frames and values
> that prove it. Don't fix it yet.

**Wrong value, no crash**

> `/odom` drifts after ~10 s. In my Neovim (socket `/tmp/nvim-debug.sock`),
> put a conditional breakpoint in `Integrator::update` when `dt > 0.1`, start
> the node, and report `dt`, `state_` and the caller when it stops.

**Probe a hypothesis**

> I think `sensors_` loses `imu` after a reconfigure. Write a gdb script that
> breaks on every `sensors_` insert and erase and prints the key, run it in
> batch mode, and show me the log.

## Make the agent show evidence

- **Frames and values, not a story.** A good answer names the frame
  (`CrashNode::sample` at `crash_node.cpp:40`), the value (`s = 0x0`,
  `name = "imu"`) and the source line that produces it.
- **Logs on disk.** Every gdb run goes through `tee logs/<slug>.log`, so you
  can read what the agent read.
- **Diagnose, then fix.** Ask for the cause first. A fix proposed before the
  backtrace is a guess.
- **Re-run after the fix.** The same batch command must now run past tick 5.

## Failure modes seen

| What happened | Why | Guardrail |
|---|---|---|
| Breakpoint on the wrong line | A formatter reflowed the file after it was written; line numbers moved | Agent re-reads the line (`grep -n`) right before setting a breakpoint |
| `No stopped threads. Cannot move` | Step pressed while the program was running | Check the session state (`running` / `stopped`) before stepping |
| Breakpoints gone | Neovim was restarted; nvim-dap keeps them in memory | Agent re-sets breakpoints after any restart |
| `notStopped` popups, then `Frame is invalid.` in watches | gdb 15's built-in DAP server; the agent first called it harmless and guessed a cause | Exercise a UI feature end to end before documenting it; switched to cpptools |
| Headless Neovim stuck on a swap-file prompt | A session plugin restored the file the human had open | Run headless Neovim from another directory, with `-n` |
| `gdb: command not found` | gdb missing in the container | Put gdb in the image, not only in the running box |

## What the agent cannot do

- Type into an interactive `gdb` prompt or a `ros2 launch` xterm. Use batch
  mode, a gdb script, or drive Neovim over RPC.
- See your screen. Tell it which Neovim socket to use, or let it find the one
  whose `getcwd()` is the workspace.
- Attach to a process it did not start when `ptrace_scope` is 1 (the default
  on Ubuntu and Arch). Start the node under gdb instead, or see
  [Launch files and attach](launch-attach.md).
