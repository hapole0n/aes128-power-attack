# vivado -mode batch -source scripts/gen_traces.tcl -log build/traces.log -journal build/traces.jou
# Wynik: analysis/traces/raw.csv i fixed.csv
set root [file normalize [file join [file dirname [info script]] ..]]
set dir $root/build/traces
create_project traces $dir -part xc7a35tcpg236-1 -force
add_files $root/rtl/aes128.v
add_files -fileset sim_1 $root/sim/tb_aes_traces.v
set_property top aes128 [current_fileset]
set_property top tb_aes_traces [get_filesets sim_1]
set_property -name xsim.simulate.runtime -value all -objects [get_filesets sim_1]
launch_simulation
close_sim
set xs $dir/traces.sim/sim_1/behav/xsim
set f [open $xs/simulate.log]
set log [read $f]
close $f
if {[string first "TRACES OK" $log] < 0} { error "gen_traces: blad\n$log" }
file mkdir $root/analysis/traces
file copy -force $xs/raw.csv $xs/fixed.csv $root/analysis/traces/
puts "GEN TRACES OK"
