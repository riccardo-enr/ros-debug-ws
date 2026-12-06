# Pause Gazebo while gdb holds the node, resume it on continue.
# PX4 SITL is in lockstep with Gazebo's clock, so it freezes too: no
# offboard-loss failsafe. Run gdb with the same GZ_IP as the sim.
#   (gdb) source tools/gdb/pause-gz.gdb

define hook-stop
  shell gz service -s /world/default/control --reqtype gz.msgs.WorldControl --reptype gz.msgs.Boolean --timeout 2000 --req 'pause: true' > /dev/null
end

define hook-continue
  shell gz service -s /world/default/control --reqtype gz.msgs.WorldControl --reptype gz.msgs.Boolean --timeout 2000 --req 'pause: false' > /dev/null
end
