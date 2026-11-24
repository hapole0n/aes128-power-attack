# vivado -mode batch -source scripts/synth_aes.tcl -log build/synth_aes.log -journal build/synth_aes.jou
# out_of_context: rdzen ma 389 portow, a obudowa cpg236 tylko 106 pinow I/O
set root [file normalize [file join [file dirname [info script]] ..]]
file mkdir $root/build
read_verilog $root/rtl/aes128.v
synth_design -top aes128 -part xc7a35tcpg236-1 -mode out_of_context
create_clock -name clk -period 10.000 [get_ports clk]
report_utilization -file $root/build/aes_utilization.rpt
report_timing_summary -file $root/build/aes_timing.rpt
puts "AES SYNTH OK: WNS [get_property SLACK [get_timing_paths]] ns (szacunek po syntezie, zegar 10 ns)"
