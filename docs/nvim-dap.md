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

1. Cursor on line 39 (`Sensor *s = sensors_[name];`), `<leader>DB`, type
   `count_ == 5`. A plain `F9` would stop on every tick.
2. `F5`, **Launch (gdb)**, append `crash_node` to the program path, Enter,
   Enter (no args).
3. Ticks 1-4 log in the console. On tick 5 the session stops at line 39, and
   the toolbar shows ▷ (stopped) instead of ⏸ (running).
4. Variables pane: `name = "imu"`.
5. `F10`: Locals show `s = 0x0`.
6. `F10`: SIGSEGV, the stack pane shows `Sensor::read (this=0x0)`.
7. `<leader>Dt` to stop.
