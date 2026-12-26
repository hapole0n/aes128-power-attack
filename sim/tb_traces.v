`timescale 1ns / 1ps
`default_nettype none
// Records the state register of the unprotected core for the register power model.
// Writes raw.csv (random blocks) and fixed.csv (one fixed block) in the format of the first version:
// plaintext, ciphertext, state before the start and after each of the 11 clock cycles.
//
// The first testbench (coursework/sim/tb_aes_traces.v) built a block as {$random, $random, $random, $random}.
// Verilog does not say which call runs first: Vivado took them from the right, Icarus from the left, so the
// same seed gave different blocks. Here the order is written out, and the files match those of Vivado byte for byte.
module tb_traces;
    parameter integer N_RAND = 5000, N_FIX = 2000;
    localparam [127:0] KEY   = 128'h0f1571c947d9e8590cb7add6af7f6798;
    localparam [127:0] FIXED = 128'hda39a3ee5e6b4b0d3255bfef95601890;

    reg          clk = 0, rst = 1, start = 0;
    reg  [127:0] data_in = 0, block;
    wire         busy, done, trigger;
    wire [127:0] data_out;
    reg  [127:0] s [0:11];
    integer      seed = 20261202, i, t, w, fd, errors = 0;

    aes128 dut (.clk(clk), .rst(rst), .start(start), .data_in(data_in), .key(KEY),
                .busy(busy), .done(done), .trigger(trigger), .data_out(data_out));
    always #5 clk = ~clk;

    task encrypt(input [127:0] plaintext);
        begin
            @(negedge clk);
            data_in = plaintext;
            start   = 1;
            s[0]    = dut.state;
            for (t = 1; t <= 11; t = t + 1) begin
                @(negedge clk);
                start = 0;
                s[t]  = dut.state;
            end
            if (!done || busy) errors = errors + 1;
            $fwrite(fd, "%h,%h", plaintext, data_out);
            for (t = 0; t <= 11; t = t + 1) $fwrite(fd, ",%h", s[t]);
            $fwrite(fd, "\n");
        end
    endtask

    initial begin
        repeat (3) @(negedge clk);
        rst = 0;
        fd = $fopen("raw.csv", "w");
        $fwrite(fd, "pt,ct,s_prev,s0,s1,s2,s3,s4,s5,s6,s7,s8,s9,s10\n");
        for (i = 0; i < N_RAND; i = i + 1) begin
            for (w = 0; w < 4; w = w + 1) block[32*w +: 32] = $random(seed);
            encrypt(block);
        end
        $fclose(fd);
        fd = $fopen("fixed.csv", "w");
        $fwrite(fd, "pt,ct,s_prev,s0,s1,s2,s3,s4,s5,s6,s7,s8,s9,s10\n");
        for (i = 0; i < N_FIX; i = i + 1) encrypt(FIXED);
        $fclose(fd);
        if (errors == 0) $display("TRACES OK: %0d random and %0d fixed blocks", N_RAND, N_FIX);
        else             $display("TRACES FAILED: %0d errors", errors);
        $finish;
    end
endmodule
`default_nettype wire
