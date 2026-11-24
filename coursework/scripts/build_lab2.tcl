# vivado -mode batch -source scripts/build_lab2.tcl -log build/lab2.log -journal build/lab2.jou
set root [file normalize [file join [file dirname [info script]] ..]]
set dir $root/build/lab2
create_project lab2 $dir -part xc7a35tcpg236-1 -force
add_files [list $root/verify_lab2/half_adder.v $root/verify_lab2/full_adder.v]
add_files -fileset sim_1 $root/verify_lab2/stimuli.v
set_property top full_adder [current_fileset]
set_property top stimuli [get_filesets sim_1]
launch_simulation
close_sim
set f [open $dir/lab2.sim/sim_1/behav/xsim/simulate.log]
set log [read $f]
close $f
foreach {a b ci} {0 0 0  0 0 1  0 1 0  0 1 1  1 0 0  1 0 1  1 1 0  1 1 1} {
    set n [expr {$a + $b + $ci}]
    set want "a=$a b=$b cin=$ci sum=[expr {$n % 2}] carry=[expr {$n / 2}]"
    if {[string first $want $log] < 0} { error "SYMULACJA: brak linii '$want'" }
}
launch_runs synth_1 -jobs 4
wait_on_run synth_1
if {[get_property PROGRESS [get_runs synth_1]] ne "100%"} { error "SYNTEZA nieudana" }
puts "LAB2 OK: symulacja i synteza"
