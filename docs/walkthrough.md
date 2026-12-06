# Walkthrough: debugging crash_node

An end-to-end debugging session on `src/crash_demo/src/crash_node.cpp`, done
the way you would on a real node: reproduce, get a backtrace, form a
hypothesis, confirm it in the debugger, fix, verify.

Try to answer each **question** before opening it.

```mermaid
flowchart LR
  R[1. Reproduce] --> B[2. Backtrace]
  B --> H[3. Hypothesis]
  H --> C[4. Confirm in nvim-dap]
  C --> F[5. Fix]
  F --> V[6. Verify]
  V -. still broken .-> B
```

Assumes the [Setup](setup.md) is done: ROS sourced, gdb installed, and the
[nvim-dap config](nvim-dap.md#config) in place.

## 0. The code

The parts that matter:

```cpp linenums="14"
struct Sensor {
  std::string name;
  double value{0.0};
  double read() { return value += 0.1; }
};
```

```cpp linenums="22"
  CrashNode() : Node("crash_node") {
    for (const auto &name : {"gps", "baro"}) {
      owned_.push_back(std::make_unique<Sensor>(Sensor{name}));
      sensors_[name] = owned_.back().get();
    }
    timer_ = create_wall_timer(200ms, [this]() { tick(); });
  }
```

```cpp linenums="31"
  void tick() {
    ++count_;
    const std::string name = (count_ < 5) ? "gps" : "imu";
    RCLCPP_INFO(get_logger(), "tick %d: %s = %.2f", count_, name.c_str(),
                sample(name));
  }

  double sample(const std::string &name) {
    Sensor *s = sensors_[name]; // BUG: inserts nullptr for an unknown name
    return s->read();
  }
```

`sensors_` is a `std::unordered_map<std::string, Sensor *>`; the `Sensor`
objects are owned by `owned_`.

Pretend you have not read the `BUG` comment.

## 1. Reproduce

Build in Debug, so gdb has symbols and line numbers:

```sh
cd $WS && colcon build --packages-select crash_demo --cmake-args -DCMAKE_BUILD_TYPE=Debug -DCMAKE_EXPORT_COMPILE_COMMANDS=ON 2>&1 | tee logs/build-crash-demo.log
```

Run it normally:

```sh
cd $WS && source install/setup.bash && ros2 run crash_demo crash_node 2>&1 | tee logs/run-crash-node.log
```

```text
[INFO] [crash_node]: tick 1: gps = 0.10
[INFO] [crash_node]: tick 2: gps = 0.20
[INFO] [crash_node]: tick 3: gps = 0.30
[INFO] [crash_node]: tick 4: gps = 0.40
[ros2run]: Segmentation fault
```

??? question "What do you know so far, and what don't you know?"
    - It crashes every time, right after tick 4: deterministic, which makes it
      easy to debug.
    - It is a segmentation fault: an invalid memory access, typically a null
      or dangling pointer, or an out-of-bounds index.
    - Tick 5 never logs. The log line is printed *after* `sample(name)`
      returns, so the crash is inside tick 5, probably inside `sample()`.
    - Unknown: which line, and which pointer.

## 2. Get a backtrace

Run the node under gdb in batch mode: it runs, catches the signal, prints the
stack and the caller's locals, and exits.

```sh
cd $WS && source install/setup.bash && ros2 run --prefix 'gdb -q -batch -ex run -ex bt -ex "frame 1" -ex "info locals" --args' crash_demo crash_node 2>&1 | tee logs/gdb-crash-node.log
```

```text
Thread 1 "crash_node" received signal SIGSEGV, Segmentation fault.
0x00005555555729a2 in Sensor::read (this=0x0) at .../crash_node.cpp:17
17	  double read() { return value += 0.1; }
#0  Sensor::read (this=0x0) at .../crash_node.cpp:17
#1  CrashNode::sample (this=0x55555564fa20, name="imu") at .../crash_node.cpp:40
#2  CrashNode::tick (this=0x55555564fa20) at .../crash_node.cpp:34
#3  CrashNode::CrashNode()::{lambda()#1}::operator()() const at .../crash_node.cpp:27
#4  rclcpp::GenericTimer<...>::execute_callback_delegate(...) at .../rclcpp/timer.hpp:310
...
#10 main (argc=1, argv=0x7fffffffd128) at .../crash_node.cpp:51
s = 0x0
```

Read it bottom-up: `main` → `rclcpp::spin` → executor → timer → the lambda on
line 27 → `tick()` → `sample("imu")` → `Sensor::read()`.

??? question "Which frame crashed, and what is wrong in it?"
    Frame `#0`, `Sensor::read` at line 17, with **`this=0x0`**. `read()` does
    `value += 0.1`, which reads `this->value`: through a null `this` that is
    address `0x0 + offsetof(Sensor, value)`, an invalid access.

    The method itself is fine. The question is why it was called on a null
    object.

??? question "Where did the null pointer come from?"
    Frame `#1`: `CrashNode::sample` at line 40 (`return s->read();`), with
    `name="imu"` and the local **`s = 0x0`**. So `s` was null when `read()`
    was called, and `s` comes from line 39: `Sensor *s = sensors_[name];`.

## 3. Form a hypothesis

??? question "Why would `sensors_["imu"]` return a null pointer?"
    The constructor registers only `gps` and `baro`. There is no `imu`.

    `std::unordered_map::operator[]` never fails for a missing key: it
    **inserts** a value-initialized element and returns a reference to it. For
    `Sensor *` that is `nullptr`. So the lookup silently creates
    `sensors_["imu"] = nullptr` and hands it back.

**Hypothesis:** on tick 5, `sample("imu")` looks up a sensor that was never
registered. `operator[]` inserts `nullptr`, and `s->read()` dereferences it.

The hypothesis makes predictions you can check:

1. On tick 5, `sample()` is called with `name = "imu"`.
2. After line 39 runs, `s == nullptr`.
3. Before line 39, `sensors_` has 2 entries, `baro` and `gps`; after it, **3**,
   the new one `imu → 0x0`.

Step 4 checks all three in Neovim.

## 4. Confirm in nvim-dap

Open the file in Neovim, with ROS sourced:

```sh
cd $WS && source install/setup.bash && nvim src/crash_demo/src/crash_node.cpp
```

**Set a conditional breakpoint.** Cursor on line 39, `<leader>DB`, condition
`count_ == 5`.

??? question "Why conditional, and not a plain `F9`?"
    `sample()` runs on every tick. A plain breakpoint stops on ticks 1-4 too,
    where everything is fine (`gps` exists), and you would press `F5` four
    times. The condition jumps straight to the interesting call. `count_` is a
    member, so it is visible from inside `sample()`.

![Conditional breakpoint on line 39](img/01-breakpoint.svg)

**Start.** `F5` → **Launch (gdb)** → append `crash_node` to the program path →
Enter, Enter. Ticks 1-4 log in the console, then it stops on line 39.

![Stopped on line 39, tick 5](img/02-stopped.svg)

Prediction 1 holds: Scopes shows the argument `name = "imu"`.

For prediction 3, add a watch: in the Watches pane (bottom left) press `i`,
type `(int)sensors_.size()`, Enter. It reads `2`: only `baro` and `gps`. The
cast keeps the line short; the full libstdc++ type name does not fit the pane.

**Step over line 39** with `F10`:

![After F10: s is null, the map has 3 entries](img/03-null.svg)

- Locals: `s = 0x0` (prediction 2). Before the step it held garbage, because
  line 39 had not run yet.
- The watch now reads `3` (prediction 3): the lookup inserted an entry.

To see the new entry itself, run this in the `dap>` console (bottom middle);
`-exec` passes a raw gdb command:

```text
-exec p sensors_
$1 = std::unordered_map with 3 elements = {["imu"] = 0x0, ["baro"] = 0x55555593f6f0, ["gps"] = 0x555555907ff0}
```

All three predictions hold, so the hypothesis is confirmed.

**Step once more** (`F10`) and watch it crash where the backtrace said:

![SIGSEGV in Sensor::read](img/04-segfault.svg)

Stop with `<leader>Dt`.

??? question "What else could have caused `this=0x0` in `Sensor::read`, and how did the debugger rule it out?"
    - A sensor registered with a null pointer: ruled out, `baro` and `gps`
      have valid addresses.
    - A dangling pointer (owned object destroyed): that would usually give a
      non-null garbage address, not `0x0`, and `owned_` keeps the objects
      alive for the node's lifetime.
    - Memory corruption overwriting the map: possible in general, but the map
      was consistent (2 valid entries) until line 39 inserted `imu`.

## 5. Fix

??? question "What is the right fix?"
    Never use `operator[]` for a lookup that can miss. Use `find()` and handle
    the miss. Here a missing sensor is a configuration error, so warn and
    return NaN instead of crashing (other options: throw, or `.at()`, which
    throws `std::out_of_range`).

```diff
 #include <chrono>
+#include <limits>
 #include <memory>
```

```diff
   double sample(const std::string &name) {
-    Sensor *s = sensors_[name]; // BUG: inserts nullptr for an unknown name
-    return s->read();
+    auto it = sensors_.find(name);
+    if (it == sensors_.end()) {
+      RCLCPP_WARN(get_logger(), "unknown sensor '%s'", name.c_str());
+      return std::numeric_limits<double>::quiet_NaN();
+    }
+    return it->second->read();
   }
```

!!! warning "Don't commit the fix"
    The planted bug is the point of this repo. Apply the fix locally to try
    it, then `git checkout src/crash_demo` to restore it.

## 6. Verify

Rebuild and rerun:

```sh
cd $WS && colcon build --packages-select crash_demo --cmake-args -DCMAKE_BUILD_TYPE=Debug 2>&1 | tee logs/build-crash-demo.log
```

```sh
cd $WS && source install/setup.bash && timeout 3 ros2 run crash_demo crash_node 2>&1 | tee logs/run-crash-node-fixed.log
```

```text
[INFO] [crash_node]: tick 4: gps = 0.40
[WARN] [crash_node]: unknown sensor 'imu'
[INFO] [crash_node]: tick 5: imu = nan
[WARN] [crash_node]: unknown sensor 'imu'
[INFO] [crash_node]: tick 6: imu = nan
...
```

It runs past tick 5. The warning now names the real problem: the node asks for
a sensor nobody registered, which in a real system points at a launch or
parameter mistake.

## Takeaways

| Step | Tool | What it gave |
|---|---|---|
| Reproduce | `ros2 run` | Deterministic segfault after tick 4 |
| Backtrace | `gdb -batch -ex run -ex bt` | Crash in `Sensor::read(this=0x0)`, caller `sample("imu")`, `s = 0x0` |
| Hypothesis | Reading lines 22-41 | `operator[]` inserts `nullptr` for the missing `imu` |
| Confirm | nvim-dap, conditional breakpoint, watch | `name = "imu"`; after line 39 `s = 0x0` and the map grows 2 → 3 with `imu → 0x0` |
| Fix | `find()` + handle the miss | Warning and NaN instead of a crash |

- `this=0x0` in a method almost always means "called through a null pointer";
  look one frame up.
- `std::map` / `std::unordered_map` `operator[]` is an insert, not a lookup.
- Conditional breakpoints skip the iterations that work.
- Write the hypothesis as predictions, then check each one in the debugger.

Next: let an AI agent do steps 2-4 for you in
[Agent-driven nvim-dap session](ai-live-session.md).
