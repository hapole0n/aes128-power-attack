`default_nettype none
// First order domain oriented masking (DOM) of a multiplier in GF(2^2) or GF(2^4).
//
// Every value v is split into two shares, v = va ^ vb. One share alone is random.
//   f*g = fa*ga ^ fa*gb ^ fb*ga ^ fb*gb
// The two middle terms mix the shares. They get a fresh random z, and with REG = 1 a register
// holds them back until they are stable. With REG = 0 the result is the same, but the wires
// behind this module switch several times before they settle.
module dom_mul #(parameter W = 4, parameter REG = 1) (
    input  wire         clk, en,
    input  wire [W-1:0] fa, fb, ga, gb, z,
    output wire [W-1:0] qa, qb
);
    wire [W-1:0] inner_a, cross_a, inner_b, cross_b;
    gf_term #(.W(W), .CROSS(0), .REG(REG)) aa (.clk(clk), .en(en), .f(fa), .g(ga), .z(z), .q(inner_a));
    gf_term #(.W(W), .CROSS(1), .REG(REG)) ab (.clk(clk), .en(en), .f(fa), .g(gb), .z(z), .q(cross_a));
    gf_term #(.W(W), .CROSS(0), .REG(REG)) bb (.clk(clk), .en(en), .f(fb), .g(gb), .z(z), .q(inner_b));
    gf_term #(.W(W), .CROSS(1), .REG(REG)) ba (.clk(clk), .en(en), .f(fb), .g(ga), .z(z), .q(cross_b));
    assign qa = inner_a ^ cross_a;
    assign qb = inner_b ^ cross_b;
endmodule
`default_nettype wire
