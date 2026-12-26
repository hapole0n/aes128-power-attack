`default_nettype none
// One term of a masked multiplier in GF(2^2) or GF(2^4): q = f*g, or f*g ^ z when CROSS = 1.
//
// The hierarchy is kept on purpose. Without it synthesis may rewrite fa*ga ^ fa*gb as
// fa*(ga ^ gb), and the unmasked value of g would appear on a wire.
(* keep_hierarchy = "yes" *)
module gf_term #(parameter W = 4, parameter CROSS = 1, parameter REG = 1) (
    input  wire         clk, en,
    input  wire [W-1:0] f, g,
    /* verilator lint_off UNUSEDSIGNAL */
    input  wire [W-1:0] z,
    /* verilator lint_on UNUSEDSIGNAL */
    output wire [W-1:0] q
);
    `include "gf_tower.vh"
    wire [W-1:0] p;
    generate
        if (W == 4) begin : gf16
            assign p = gf16_mul(f, g);
        end else begin : gf4
            assign p = gf4_mul(f, g);
        end
    endgenerate
    share_reg #(.W(W), .REG(REG)) hold (.clk(clk), .en(en), .d(CROSS != 0 ? p ^ z : p), .q(q));
endmodule
`default_nettype wire
