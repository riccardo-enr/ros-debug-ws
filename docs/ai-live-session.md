# Agent-driven nvim-dap session

The human has Neovim open with the source. The agent sets breakpoints, starts
the debug session and reads variables, and the human watches it all in dap-ui
and can take over with the keyboard at any time.

This needs the nvim-dap setup from [nvim-dap](nvim-dap.md).

```mermaid
flowchart LR
  A[Agent] -- "nvim --server SOCK --remote-expr luaeval(...)" --> N
  subgraph N[Neovim]
    dap[nvim-dap] --- ui[dap-ui panes]
  end
  dap -- DAP --> G["cpptools + gdb"] --> P[crash_node]
  H([Human]) -- "F5 / F10 / looks at panes" --> N
```

## 1. Give Neovim a known socket

Every Neovim listens on an RPC socket. The default name has the PID in it
(`$XDG_RUNTIME_DIR/nvim.<pid>.0`), so give it a fixed one:

```sh
cd $WS && source install/setup.bash && nvim --listen /tmp/nvim-debug.sock src/crash_demo/src/crash_node.cpp
```

Tell the agent the socket. Without `--listen`, the agent can find the right
instance by asking each one for its working directory:

```sh
for s in $XDG_RUNTIME_DIR/nvim.*; do echo "$s $(nvim --server $s --remote-expr 'getcwd()')"; done
```

!!! note "distrobox"
    Neovim runs in the box, the agent usually on the host. `/tmp` and
    `$XDG_RUNTIME_DIR` are shared by distrobox, so `nvim --server` from the
    host reaches the Neovim in the box.

## 2. Set a breakpoint

```sh
nvim --server /tmp/nvim-debug.sock --remote-expr 'luaeval("require(\"dap.breakpoints\").set({ condition = \"count_ == 5\" }, vim.fn.bufnr(\"crash_node.cpp\"), 39)")'
```

The sign shows up in the human's gutter. `set` takes a buffer number and a line,
so it does not move the human's cursor (`require("dap").toggle_breakpoint()`
would act on the cursor line).

## 3. Start the session

Reuse the **Launch (gdb)** configuration with the program and args filled in,
so there are no prompts:

```sh
nvim --server /tmp/nvim-debug.sock --remote-expr 'luaeval("require(\"dap\").run(vim.tbl_extend(\"force\", require(\"dap\").configurations.cpp[1], { program = vim.fn.getcwd() .. \"/install/crash_demo/lib/crash_demo/crash_node\", args = {} })) or \"started\"")'
```

dap-ui opens, the node runs, and on tick 5 it stops at line 39. This is what
the human sees after steps 2 and 3, both sent by the agent:

![Session started by the agent, stopped on line 39](img/02-stopped.svg)

## 4. Check where it stopped

```sh
nvim --server /tmp/nvim-debug.sock --remote-expr 'luaeval("(function() local s = require(\"dap\").session(); if not s then return \"no session\" end; local f = s.current_frame; return f and (f.name .. \":\" .. f.line) or \"running\" end)()")'
```

Returns `CrashNode::sample:39` once stopped, `running` before.

## 5. Read variables

Ask for the scopes of the current frame, then the variables of the first scope.
This is what the variables pane shows:

```sh
nvim --server /tmp/nvim-debug.sock --remote-expr 'luaeval("(function() local s = require(\"dap\").session(); local out; s:request(\"scopes\", { frameId = s.current_frame.id }, function(err, r) if err then out = err.message return end; s:request(\"variables\", { variablesReference = r.scopes[1].variablesReference }, function(e2, v) local t = {}; for _, x in ipairs(v.variables) do table.insert(t, x.name .. \" = \" .. x.value) end; out = r.scopes[1].name .. \": \" .. table.concat(t, \" | \") end) end); vim.wait(3000, function() return out ~= nil end); return out or \"timeout\" end)()")'
```

```text
Arguments: this = 0x55555564fe40 | name = "imu"
```

## 6. Step and stop

```sh
nvim --server /tmp/nvim-debug.sock --remote-expr 'luaeval("require(\"dap\").step_over() or \"ok\"")'
```

```sh
nvim --server /tmp/nvim-debug.sock --remote-expr 'luaeval("require(\"dap\").terminate() or \"ok\"")'
```

## When to use which

| Situation | Use |
|---|---|
| Node crashes, you want the cause | [Batch gdb](ai-crash-triage.md): faster, no Neovim needed |
| Wrong value, no crash | Live session: breakpoint + variables, human inspects too |
| Teaching / reviewing the agent's reasoning | Live session: you see every stop it makes |
| Headless machine, robot over SSH | Batch gdb or core dump |

!!! warning "Known rough edges"
    - The `remote-expr` one-liners are fragile to quote. Past one or two, put
      the Lua in a file and run `--remote-expr 'luaeval("dofile(\"/path/x.lua\")")'`.
    - Long libstdc++ type names fill dap-ui's side panes. Cast in watches,
      e.g. `(int)sensors_.size()`.
    - Breakpoints live in that Neovim instance only. A restart loses them.
