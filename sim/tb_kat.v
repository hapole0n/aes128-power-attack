`timescale 1ns / 1ps
`default_nettype none
// Known answer test: FIPS-197 and NIST AESAVS vectors on the chosen core.
// Checks the ciphertext, the number of clock cycles, one trigger pulse per block,
// and that start is ignored while the core is busy.
module tb_kat;
    parameter integer CORE = 0;
    parameter integer N = 286;       // how many vectors of the file
    localparam integer CYCLES = CORE == 2 ? 91 : 11;

    reg          clk = 0, rst = 1, start = 0;
    reg  [127:0] data_in = 0, key = 0;
    wire         busy, done, trigger;
    wire [127:0] data_out;
    reg  [383:0] vectors [0:285];
    reg  [127:0] want;
    integer      i, cycles, triggers, errors = 0;

    aes_any #(.CORE(CORE)) dut (.clk(clk), .rst(rst), .start(start), .data_in(data_in), .key(key),
                                .busy(busy), .done(done), .trigger(trigger), .data_out(data_out));
    always #5 clk = ~clk;

    initial begin
        $readmemh("sim/kat_vectors.hex", vectors);
        repeat (3) @(negedge clk);
        #1 rst = 0;
        for (i = 0; i < N; i = i + 1) begin
            @(negedge clk); #1;
            {key, data_in, want} = vectors[i];
            start = 1;
            @(negedge clk); #1;
            cycles   = 1;
            triggers = {31'd0, trigger};
            while (!done && cycles < 200) begin
                // a second start with other data in cycles 3 and 4 must change nothing
                start = (cycles == 3 || cycles == 4);
                if (start) {key, data_in} = ~vectors[i][383:128];
                @(negedge clk); #1;
                cycles   = cycles + 1;
                triggers = triggers + {31'd0, trigger};
            end
            start = 0;
            if (data_out !== want || busy !== 1'b0 || cycles != CYCLES || triggers != 1) begin
                errors = errors + 1;
                $display("FAIL vector %0d: got %h, want %h, %0d cycles, %0d triggers",
                         i, data_out, want, cycles, triggers);
            end
        end
        if (errors == 0) $display("KAT OK: core %0d, %0d vectors, %0d cycles per block", CORE, N, CYCLES);
        else             $display("KAT FAILED: core %0d, %0d errors", CORE, errors);
        $finish;
    end
endmodule
`default_nettype wire
