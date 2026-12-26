`default_nettype none
// AES-128 encryption with first order Boolean masking of the state and of the key schedule.
//
// The ports are those of aes128, but every 128-bit value comes and goes in two shares:
//   plaintext = data_in_a ^ data_in_b,  key = key_a ^ key_b,  ciphertext = data_out_a ^ data_out_b.
// Inside, no register holds an unmasked byte of the state or of the key, and no wire settles on one.
//
//   REG = 1  registers inside the S-box (DOM), 9 clock cycles per round, done after 91 cycles,
//            160 fresh random bits per cycle
//   REG = 0  the same equations without these registers, one round per cycle, done after 11 cycles,
//            360 fresh random bits per cycle. Kept as a counterexample: it leaks through glitches.
module aes128_masked #(parameter REG = 1) (
    input  wire         clk,
    input  wire         rst,
    input  wire         start,
    input  wire [127:0] data_in_a,
    input  wire [127:0] data_in_b,
    input  wire [127:0] key_a,
    input  wire [127:0] key_b,
    input  wire [(REG != 0 ? 160 : 360) - 1:0] rnd,   // new random bits in every clock cycle
    output reg          busy,
    output reg          done,
    output reg          trigger,
    output wire [127:0] data_out_a,
    output wire [127:0] data_out_b
);
    `include "aes_func.vh"

    (* dont_touch = "true", keep *) reg [127:0] state_a, state_b, rkey_a, rkey_b;
    reg [3:0] round;
    reg [7:0] rcon;
    reg [8:0] phase;                                   // one hot, stage of the S-box
    wire last = REG != 0 ? phase[8] : 1'b1;            // the round is ready

    // 16 S-boxes for the state (SubBytes and ShiftRows) and 4 for the key schedule
    wire [159:0] in_a, in_b, out_a, out_b;
    wire [127:0] mc_a, mc_b;
    wire [127:0] sr_a = out_a[159:32];
    wire [127:0] sr_b = out_b[159:32];
    wire [31:0]  sw_a = out_a[31:0];
    wire [31:0]  sw_b = out_b[31:0];
    genvar c, r, i;
    generate
        for (c = 0; c < 4; c = c + 1) begin : col
            for (r = 0; r < 4; r = r + 1) begin : row
                assign in_a[159 - 8*(4*c + r) -: 8] = state_a[127 - 8*(4*((c + r) % 4) + r) -: 8];
                assign in_b[159 - 8*(4*c + r) -: 8] = state_b[127 - 8*(4*((c + r) % 4) + r) -: 8];
            end
            assign mc_a[127 - 32*c -: 32] = mixcol(sr_a[127 - 32*c -: 32]);
            assign mc_b[127 - 32*c -: 32] = mixcol(sr_b[127 - 32*c -: 32]);
        end
        assign in_a[31:0] = {rkey_a[23:0], rkey_a[31:24]};
        assign in_b[31:0] = {rkey_b[23:0], rkey_b[31:24]};

        for (i = 0; i < 20; i = i + 1) begin : sbox
            wire [17:0] z;
            if (REG != 0) begin : shared_random
                // the stages work in different cycles, so the same 8 wires bring fresh bits to all of them
                assign z = {rnd[8*i +: 8], rnd[8*i +: 4], rnd[8*i +: 2], rnd[8*i +: 4]};
            end else begin : own_random
                assign z = rnd[18*i +: 18];
            end
            masked_sbox #(.REG(REG)) box (.clk(clk), .en(phase[7:0]), .xa(in_a[8*i +: 8]), .xb(in_b[8*i +: 8]),
                                         .z(z), .ya(out_a[8*i +: 8]), .yb(out_b[8*i +: 8]));
        end
    endgenerate

    // the next round key, each share alone; the round constant goes to one share
    wire [31:0] w0_a = rkey_a[127:96] ^ sw_a ^ {rcon, 24'd0};
    wire [31:0] w1_a = rkey_a[95:64] ^ w0_a;
    wire [31:0] w2_a = rkey_a[63:32] ^ w1_a;
    wire [31:0] w3_a = rkey_a[31:0] ^ w2_a;
    wire [31:0] w0_b = rkey_b[127:96] ^ sw_b;
    wire [31:0] w1_b = rkey_b[95:64] ^ w0_b;
    wire [31:0] w2_b = rkey_b[63:32] ^ w1_b;
    wire [31:0] w3_b = rkey_b[31:0] ^ w2_b;
    wire [127:0] next_key_a = {w0_a, w1_a, w2_a, w3_a};
    wire [127:0] next_key_b = {w0_b, w1_b, w2_b, w3_b};

    assign data_out_a = state_a;
    assign data_out_b = state_b;

    always @(posedge clk) begin
        done    <= 1'b0;
        trigger <= 1'b0;
        if (rst) begin
            busy    <= 1'b0;
            state_a <= 128'd0;
            state_b <= 128'd0;
            rkey_a  <= 128'd0;
            rkey_b  <= 128'd0;
            round   <= 4'd0;
            rcon    <= 8'h01;
            phase   <= 9'h000;
        end else if (!busy) begin
            phase <= 9'h000;
            if (start) begin
                state_a <= data_in_a ^ key_a;
                state_b <= data_in_b ^ key_b;
                rkey_a  <= key_a;
                rkey_b  <= key_b;
                rcon    <= 8'h01;
                round   <= 4'd1;
                busy    <= 1'b1;
                trigger <= 1'b1;
                phase   <= 9'h001;
            end
        end else begin
            phase <= {phase[7:0], phase[8]};
            if (last) begin
                state_a <= (round == 4'd10 ? sr_a : mc_a) ^ next_key_a;
                state_b <= (round == 4'd10 ? sr_b : mc_b) ^ next_key_b;
                rkey_a  <= next_key_a;
                rkey_b  <= next_key_b;
                rcon    <= xtime(rcon);
                round   <= round + 4'd1;
                if (round == 4'd10) begin
                    busy <= 1'b0;
                    done <= 1'b1;
                end
            end
        end
    end
endmodule
`default_nettype wire
