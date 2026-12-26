`default_nettype none
// AES-128 encryption without protection, one round per clock cycle (FIPS-197).
//
// Pulse start while busy = 0. After 11 clock cycles done = 1 for one cycle and data_out
// (the state register) stays valid until the next start. trigger = 1 in the first round,
// that is where an oscilloscope would begin to record. Byte 0 is in bits [127:120].
module aes128 (
    input  wire         clk,
    input  wire         rst,
    input  wire         start,
    input  wire [127:0] data_in,
    input  wire [127:0] key,
    output reg          busy,
    output reg          done,
    output reg          trigger,
    output wire [127:0] data_out
);
    `include "aes_func.vh"

    // dont_touch: no copies of these registers, the power model counts them
    (* dont_touch = "true", keep *) reg [127:0] state, rkey;
    reg [3:0] round;
    reg [7:0] rcon;

    // SubBytes and ShiftRows: the byte in column c, row r comes from column (c + r) mod 4
    wire [127:0] sr, mc;
    genvar c, r;
    generate
        for (c = 0; c < 4; c = c + 1) begin : col
            for (r = 0; r < 4; r = r + 1) begin : row
                aes_sbox sb (.x(state[127 - 8*(4*((c + r) % 4) + r) -: 8]), .y(sr[127 - 8*(4*c + r) -: 8]));
            end
            assign mc[127 - 32*c -: 32] = mixcol(sr[127 - 32*c -: 32]);
        end
    endgenerate

    // the next round key is computed on the fly
    wire [31:0] sw;
    aes_sbox sk3 (.x(rkey[23:16]), .y(sw[31:24]));
    aes_sbox sk2 (.x(rkey[15:8]),  .y(sw[23:16]));
    aes_sbox sk1 (.x(rkey[7:0]),   .y(sw[15:8]));
    aes_sbox sk0 (.x(rkey[31:24]), .y(sw[7:0]));
    wire [31:0] w0 = rkey[127:96] ^ sw ^ {rcon, 24'd0};
    wire [31:0] w1 = rkey[95:64] ^ w0;
    wire [31:0] w2 = rkey[63:32] ^ w1;
    wire [31:0] w3 = rkey[31:0] ^ w2;
    wire [127:0] next_key = {w0, w1, w2, w3};

    assign data_out = state;

    always @(posedge clk) begin
        done    <= 1'b0;
        trigger <= 1'b0;
        if (rst) begin
            busy  <= 1'b0;
            state <= 128'd0;
            rkey  <= 128'd0;
            round <= 4'd0;
            rcon  <= 8'h01;
        end else if (!busy) begin
            if (start) begin
                state   <= data_in ^ key;
                rkey    <= key;
                rcon    <= 8'h01;
                round   <= 4'd1;
                busy    <= 1'b1;
                trigger <= 1'b1;
            end
        end else begin
            state <= (round == 4'd10 ? sr : mc) ^ next_key;
            rkey  <= next_key;
            rcon  <= xtime(rcon);
            round <= round + 4'd1;
            if (round == 4'd10) begin
                busy <= 1'b0;
                done <= 1'b1;
            end
        end
    end
endmodule
`default_nettype wire
