# nvim-dap

Visual debugging in Neovim: breakpoints in the gutter, variables, call stack
and watches in panes. It is also the surface the agent drives in
[Agent-driven nvim-dap session](ai-live-session.md).

## How it fits together

```mermaid
sequenceDiagram
  participant N as nvim-dap
  participant G as gdb -i dap
  participant P as crash_node
  N->>G: initialize, launch(program)
  G->>P: run
  N->>G: setBreakpoints(line 39 if count_ == 5)
  P-->>G: hits line 39 on tick 5
  G-->>N: stopped (breakpoint)
  N->>G: scopes, variables, stackTrace
  Note over N: dap-ui shows name = "imu"
  N->>G: next (F10)
  G-->>N: stopped, s = 0x0
```

No extra adapter is needed: gdb 14+ speaks DAP itself with `gdb -i dap`.

## Config

A lazy.nvim spec; save it as `lua/plugins/dap.lua` in your Neovim config.

```lua
-- C++ debugging through gdb's built-in DAP server (gdb >= 14, `gdb -i dap`).
-- ROS 2: start nvim after `source install/setup.bash`, so gdb inherits the
-- ROS environment. Build with -DCMAKE_BUILD_TYPE=Debug.

local function pick_program()
  local guess = vim.fn.glob(vim.fn.getcwd() .. "/install/*/lib/*/", false, true)[1]
    or (vim.fn.getcwd() .. "/")
  return vim.fn.input("Program: ", guess, "file")
end

return {
  {
    "mfussenegger/nvim-dap",
    dependencies = {
      { "rcarriga/nvim-dap-ui", dependencies = { "nvim-neotest/nvim-nio" }, opts = {} },
    },
    keys = {
      { "<F5>", function() require("dap").continue() end, desc = "Debug: start/continue" },
      { "<F9>", function() require("dap").toggle_breakpoint() end, desc = "Debug: toggle breakpoint" },
      { "<F10>", function() require("dap").step_over() end, desc = "Debug: step over" },
      { "<F11>", function() require("dap").step_into() end, desc = "Debug: step into" },
      { "<F12>", function() require("dap").step_out() end, desc = "Debug: step out" },
      { "<leader>Db", function() require("dap").toggle_breakpoint() end, desc = "Toggle breakpoint" },
      { "<leader>DB", function() require("dap").set_breakpoint(vim.fn.input("Condition: ")) end, desc = "Conditional breakpoint" },
      { "<leader>Dc", function() require("dap").run_to_cursor() end, desc = "Run to cursor" },
      { "<leader>Dl", function() require("dap").run_last() end, desc = "Rerun last" },
      { "<leader>Dt", function() require("dap").terminate() end, desc = "Terminate" },
      { "<leader>Du", function() require("dapui").toggle() end, desc = "Toggle debug UI" },
      { "<leader>De", function() require("dapui").eval() end, mode = { "n", "v" }, desc = "Eval" },
    },
    config = function()
      local dap, dapui = require("dap"), require("dapui")

      -- gdb 15's DAP `launch` runs the program before configurationDone, so
      -- setExceptionBreakpoints/configurationDone fail with "notStopped".
      -- Harmless: breakpoints are still set and hit. Delete with gdb >= 16.
      local notify = vim.notify
      vim.notify = function(msg, ...)
        if type(msg) == "string" and msg:find("notStopped", 1, true) then return end
        return notify(msg, ...)
      end

      dap.adapters.gdb = {
        type = "executable",
        command = "gdb",
        args = { "-q", "-i", "dap", "-ex", "set debuginfod enabled off", "-ex", "set print pretty on" },
      }
      dap.configurations.cpp = {
        {
          name = "Launch (gdb)",
          type = "gdb",
          request = "launch",
          program = pick_program,
          args = function() return vim.split(vim.fn.input("Args: "), " ", { trimempty = true }) end,
          cwd = "${workspaceFolder}",
          stopAtBeginningOfMainSubprogram = false,
        },
        {
          name = "Attach to process (gdb)",
          type = "gdb",
          request = "attach",
          pid = require("dap.utils").pick_process,
        },
      }
      dap.configurations.c = dap.configurations.cpp

      dap.listeners.after.event_initialized.dapui = dapui.open
      dap.listeners.before.event_terminated.dapui = dapui.close
      dap.listeners.before.event_exited.dapui = dapui.close
    end,
  },
}
```

If `<leader>D` clashes with your mappings, change the prefix. With which-key,
add `{ "<leader>D", group = "debug" }` to its own `spec` list: a second
which-key spec in another file replaces the list instead of merging it.

!!! important "Start Neovim with ROS sourced"
    gdb inherits Neovim's environment. Without `source install/setup.bash`
    the node cannot find its ROS libraries.

## Keys

| Key | Does |
|---|---|
| `F5` | Start / continue |
| `F9` | Toggle breakpoint |
| `F10` / `F11` / `F12` | Step over / into / out |
| `<leader>DB` | Conditional breakpoint |
| `<leader>Dc` | Run to cursor |
| `<leader>Dl` | Rerun last configuration |
| `<leader>De` | Evaluate expression under cursor |
| `<leader>Du` | Toggle the panes |
| `<leader>Dt` | Terminate the session (panes close) |

## Manual walkthrough on crash_node

The screenshots are real captures of this session (regenerate with
`pixi run screens`).

**1. Set the breakpoint.** Cursor on line 39 (`Sensor *s = sensors_[name];`),
`<leader>DB`, type `count_ == 5`. A plain `F9` would stop on every tick. The
`C` sign in the gutter marks a conditional breakpoint.

![Conditional breakpoint on line 39](img/01-breakpoint.svg)

**2. Start.** `F5`, **Launch (gdb)**, append `crash_node` to the program path,
Enter, Enter (no args).

**3. It stops on tick 5.** Ticks 1-4 log in the console (bottom). The arrow
`→ 39` marks the current line, and the toolbar shows ▷ (stopped) instead of ⏸
(running).

![Stopped on line 39, tick 5](img/02-stopped.svg)

What each pane shows:

| Pane | Position | Here |
|---|---|---|
| Scopes | top left | Arguments `name = "imu"`; Locals `s` is still garbage, the lookup has not run yet |
| Breakpoints | middle left | `crash_node.cpp:39`, `Condition: count_ == 5` |
| Stacks | lower left | `CrashNode::sample` ← `CrashNode::tick` ← timer ← executor ← `rclcpp::spin` |
| Watches | bottom left | Empty; add expressions to track them at every stop |
| Console (REPL) | bottom middle | Program output and a `dap>` prompt |

**4. Step over the lookup.** `F10`: the arrow moves to line 40, and Locals show
`s = 0x0`. `operator[]` just inserted a null pointer for `"imu"`.

![After F10: s is null](img/03-null.svg)

**5. Step into the crash.** `F10` again: SIGSEGV. The stack's top frame is
`Sensor::read` at line 17, and Arguments show `this = 0x0`.

![SIGSEGV in Sensor::read](img/04-segfault.svg)

**6. Stop.** `<leader>Dt`.
