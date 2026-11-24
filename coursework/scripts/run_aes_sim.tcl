# vivado -mode batch -source scripts/run_aes_sim.tcl -log build/aes_sim.log -journal build/aes_sim.jou
set root [file normalize [file join [file dirname [info script]] ..]]
set dir $root/build/aes_sim
create_project aes_sim $dir -part xc7a35tcpg236-1 -force
add_files $root/rtl/aes128.v
add_files -fileset sim_1 $root/sim/tb_aes128_fips.v
set_property top aes128 [current_fileset]
set_property top tb_aes128_fips [get_filesets sim_1]
launch_simulation
close_sim
set f [open $dir/aes_sim.sim/sim_1/behav/xsim/simulate.log]
set log [read $f]
close $f
if {[string first "TEST OK" $log] < 0} { error "FIPS-197: test nie przeszedl\n$log" }
puts "AES FIPS-197 OK"
