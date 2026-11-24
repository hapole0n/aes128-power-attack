`timescale 1ns / 1ps
// Test rdzenia: FIPS-197 zal. C.1 oraz zal. B. Wynik: "TEST OK" albo "TEST BLAD".
module tb_aes128_fips;
    reg clk = 0, rst = 1, start = 0;
    reg  [127:0] data_in = 0, key = 0;
    wire busy, done, trigger;
    wire [127:0] data_out;
    integer errors = 0, cycles, trig;

    aes128 dut(.clk(clk), .rst(rst), .start(start), .data_in(data_in), .key(key),
               .busy(busy), .done(done), .trigger(trigger), .data_out(data_out));

    always #5 clk = ~clk;

    task encrypt(input [127:0] k, input [127:0] p, input [127:0] expected);
        begin
            @(negedge clk);
            key = k; data_in = p; start = 1;
            @(negedge clk);
            start = 0;
            cycles = 1; trig = trigger;
            while (!done && cycles < 50) begin
                // start przy busy=1 (takty 3-4) z innymi danymi musi zostac zignorowany
                start   = (cycles == 3 || cycles == 4);
                data_in = start ? ~p : p;
                key     = start ? ~k : k;
                @(negedge clk);
                cycles = cycles + 1; trig = trig + trigger;
            end
            $display("pt=%h key=%h ct=%h (%0d taktow)", p, k, data_out, cycles);
            if (data_out !== expected || done !== 1 || busy !== 0 || cycles != 11 || trig != 1) begin
                errors = errors + 1;
                $display("BLAD: oczekiwano %h, 11 taktow, jeden trigger", expected);
            end
        end
    endtask

    initial begin
        repeat (3) @(negedge clk);
        rst = 0;
        encrypt(128'h000102030405060708090a0b0c0d0e0f, 128'h00112233445566778899aabbccddeeff,
                128'h69c4e0d86a7b0430d8cdb78070b4c55a);
        encrypt(128'h2b7e151628aed2a6abf7158809cf4f3c, 128'h3243f6a8885a308d313198a2e0370734,
                128'h3925841d02dc09fbdc118597196a0b32);
        if (errors == 0) $display("TEST OK");
        else             $display("TEST BLAD: %0d", errors);
        $finish;
    end
endmodule
