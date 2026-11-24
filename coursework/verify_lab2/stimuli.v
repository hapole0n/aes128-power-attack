`timescale 1ns / 1ps
module stimuli();
    wire sum,carry;
    reg a,b,cin;

    full_adder dut(a,b,cin,sum,carry);

    initial
    begin
        // $monitor dodany wzgledem instrukcji: scripts/build_lab2.tcl sprawdza wynik w logu
        $monitor("a=%b b=%b cin=%b sum=%b carry=%b",a,b,cin,sum,carry);
        a=0;b=0;cin=0;
    #10 a=0;b=0;cin=1;
    #10 a=0;b=1;cin=0;
    #10 a=0;b=1;cin=1;
    #10 a=1;b=0;cin=0;
    #10 a=1;b=0;cin=1;
    #10 a=1;b=1;cin=0;
    #10 a=1;b=1;cin=1;
    #10 $finish;
    end
endmodule
