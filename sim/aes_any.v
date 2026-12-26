`default_nettype none
// The three cores behind one interface, for testbenches. The masks live only in here:
// the wrapper splits the inputs into two random shares and joins the shares of the result.
//   CORE = 0  aes128                    no protection
//   CORE = 1  aes128_masked, REG = 0    masked, no registers inside the S-box
//   CORE = 2  aes128_masked, REG = 1    masked, DOM
module aes_any #(parameter CORE = 0) (
    input  wire         clk, rst, start,
    input  wire [127:0] data_in, key,
    output wire         busy, done, trigger,
    output wire [127:0] data_out
);
    generate
        if (CORE == 0) begin : plain
            aes128 core (.clk(clk), .rst(rst), .start(start), .data_in(data_in), .key(key),
                         .busy(busy), .done(done), .trigger(trigger), .data_out(data_out));
        end else begin : masked
            localparam BITS = CORE == 1 ? 360 : 160;
            reg  [383:0] rnd;
            reg  [127:0] mask_d, mask_k;
            wire [127:0] out_a, out_b;
            integer i;
            always @(negedge clk) begin
                for (i = 0; i < 12; i = i + 1) rnd[32*i +: 32] = $urandom;
                for (i = 0; i < 4; i = i + 1) begin
                    mask_d[32*i +: 32] = $urandom;
                    mask_k[32*i +: 32] = $urandom;
                end
            end
            aes128_masked #(.REG(CORE - 1)) core (
                .clk(clk), .rst(rst), .start(start),
                .data_in_a(data_in ^ mask_d), .data_in_b(mask_d), .key_a(key ^ mask_k), .key_b(mask_k),
                .rnd(rnd[BITS-1:0]), .busy(busy), .done(done), .trigger(trigger),
                .data_out_a(out_a), .data_out_b(out_b));
            assign data_out = out_a ^ out_b;
        end
    endgenerate
endmodule
`default_nettype wire
