set pagination off
set breakpoint pending on
handle SIGCONT noprint nostop
source tools/gdb/mppi_logpoint.py
run
bt
