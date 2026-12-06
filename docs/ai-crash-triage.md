# Crash triage with batch gdb

The first thing to hand an agent when a node crashes. No human interaction:
gdb runs the node, catches the signal, prints what matters and exits. The agent
reads the log and explains the crash.

```mermaid
sequenceDiagram
  participant H as Human
  participant A as Agent
  participant G as gdb -batch
  participant N as Node
  H->>A: "crash_node segfaults after a second, why?"
  A->>A: colcon build (Debug)
  A->>G: ros2 run --prefix "gdb -batch -ex run -ex bt ..."
  G->>N: run
  N-->>G: SIGSEGV
  G-->>A: backtrace + locals (log file)
  A->>A: read source at the frames
  A-->>H: cause, evidence, proposed fix
```

## The command

```sh
cd $WS && source install/setup.bash && ros2 run --prefix 'gdb -q -batch -ex run -ex bt -ex "frame 1" -ex "info locals" --args' crash_demo crash_node 2>&1 | tee logs/gdb-crash-node.log
```

What each piece buys:

| Piece | Why |
|---|---|
| `-q -batch` | No banner, no prompt; gdb exits after the last `-ex` |
| `-ex run` | Start the node immediately |
| `-ex bt` | Backtrace of the crashing thread |
| `-ex "frame 1" -ex "info locals"` | Locals of the caller, often where the bad value came from |
| `--args` | Everything after the executable goes to the node (`--ros-args ...` works) |
| `tee logs/...` | The agent reads the full output, the human sees it live |

Add `-ex "thread apply all bt"` when the crash may involve another thread
(multi-threaded executors, DDS).

Wrap it in `timeout 30` if the bug might not trigger: a node that never
crashes would keep gdb running forever.

## What the agent gets

```text
[INFO] [crash_node]: tick 4: gps = 0.40

Thread 1 "crash_node" received signal SIGSEGV, Segmentation fault.
0x00005555555729a2 in Sensor::read (this=0x0) at .../crash_node.cpp:17
#0  Sensor::read (this=0x0) at .../crash_node.cpp:17
#1  CrashNode::sample (this=0x55555564fa20, name="imu") at .../crash_node.cpp:40
#2  CrashNode::tick (this=0x55555564fa20) at .../crash_node.cpp:34
...
s = 0x0
```

From this the agent can state, with evidence: `this=0x0` in `Sensor::read`,
called from `sample("imu")` where `s = 0x0`, so the map lookup at line 39
returned a null pointer for `"imu"`. Reading lines 39-40 shows `operator[]`,
which inserts a default `nullptr` for a missing key.

## Going deeper without interaction

Batch gdb takes any gdb command, so the agent can iterate: run, read, refine.

```sh
gdb -q -batch \
  -ex "break crash_node.cpp:39 if count_ == 5" \
  -ex run \
  -ex "p name" -ex "p sensors_.size()" -ex "p sensors_" \
  -ex next -ex "p s" \
  --args install/crash_demo/lib/crash_demo/crash_node 2>&1 | tee logs/gdb-probe.log
```

```text
Thread 1 "crash_node" hit Breakpoint 1, CrashNode::sample (this=0x55555564fa20, name="imu") at .../crash_node.cpp:39
39	    Sensor *s = sensors_[name]; // BUG: inserts nullptr for an unknown name
$1 = "imu"
$2 = 2
$3 = std::unordered_map with 2 elements = {["baro"] = 0x55555593f710, ["gps"] = 0x555555908010}
40	    return s->read();
$4 = (Sensor *) 0x0
```

The map holds only `baro` and `gps`, so the lookup for `imu` creates the null
entry. That is the whole diagnosis, found without a human at the keyboard.

For longer probes, put the commands in a file and pass `-x probe.gdb`.

## Core dumps

For crashes that only happen in a launch file or on a robot, let the node dump
core and give the agent the core file:

```sh
ulimit -c unlimited
```

```sh
gdb -q -batch -ex bt -ex "info locals" install/crash_demo/lib/crash_demo/crash_node core 2>&1 | tee logs/gdb-core.log
```

On systemd hosts cores go to `coredumpctl`
(`coredumpctl gdb crash_node`) instead of the working directory.
