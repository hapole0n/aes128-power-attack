`timescale 1ns / 1ps
// Zbieranie danych do sladow mocy: dla kazdego szyfrowania zapisuje pt, ct
// i rejestr state przed startem (s_prev) oraz po kazdym z 11 taktow (s0..s10).
// raw.csv   - N_RAND losowych blokow (atak CPA/DPA, grupa "random" TVLA)
// fixed.csv - N_FIX szyfrowan stalego bloku (grupa "fixed" TVLA)
module tb_aes_traces;
    localparam [127:0] KEY   = 128'h0f1571c947d9e8590cb7add6af7f6798; // znany klucz
    localparam [127:0] FIXED = 128'hda39a3ee5e6b4b0d3255bfef95601890; // blok "fixed" (TVLA)
    localparam integer N_RAND = 5000, N_FIX = 2000;
    integer seed = 20261202; // stale ziarno: powtarzalne dane

    reg clk = 0, rst = 1, start = 0;
    reg  [127:0] data_in = 0;
    wire busy, done, trigger;
    wire [127:0] data_out;
    integer i, t, fd, errors = 0;

    aes128 dut(.clk(clk), .rst(rst), .start(start), .data_in(data_in), .key(KEY),
               .busy(busy), .done(done), .trigger(trigger), .data_out(data_out));

    always #5 clk = ~clk;

    task encrypt(input [127:0] p);
        begin
            @(negedge clk);
            data_in = p; start = 1;
            $fwrite(fd, "%h,", p);
            // s_prev: stan sprzed zaladowania (poprzedni szyfrogram)
            begin : grab
                reg [127:0] s [0:11];
                s[0] = dut.state;
                for (t = 1; t <= 11; t = t + 1) begin
                    @(negedge clk);
                    start = 0;
                    s[t] = dut.state;
                end
                if (!done) errors = errors + 1;
                $fwrite(fd, "%h", data_out);
                for (t = 0; t <= 11; t = t + 1) $fwrite(fd, ",%h", s[t]);
                $fwrite(fd, "\n");
            end
        end
    endtask

    function [127:0] rand128(input dummy);
        rand128 = {$random(seed), $random(seed), $random(seed), $random(seed)};
    endfunction

    initial begin
        repeat (3) @(negedge clk);
        rst = 0;
        fd = $fopen("raw.csv", "w");
        $fwrite(fd, "pt,ct,s_prev,s0,s1,s2,s3,s4,s5,s6,s7,s8,s9,s10\n");
        for (i = 0; i < N_RAND; i = i + 1) encrypt(rand128(0));
        $fclose(fd);
        fd = $fopen("fixed.csv", "w");
        $fwrite(fd, "pt,ct,s_prev,s0,s1,s2,s3,s4,s5,s6,s7,s8,s9,s10\n");
        for (i = 0; i < N_FIX; i = i + 1) encrypt(FIXED);
        $fclose(fd);
        if (errors == 0) $display("TRACES OK: %0d + %0d szyfrowan, klucz %h", N_RAND, N_FIX, KEY);
        else             $display("TRACES BLAD: %0d", errors);
        $finish;
    end
endmodule
