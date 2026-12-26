`default_nettype none
// Masked AES S-box in two shares: when x = xa ^ xb, the output satisfies S(x) = ya ^ yb.
//
// The inverse in GF(2^8) is computed in a tower field with six DOM multipliers.
//   t = {h, l}                      change of basis                stage 1
//   d = l*h + l^2 + 10*h^2          in GF(2^4), d = {dh, dl}       stages 2 and 3
//   e = 1/(dl*dh + dl^2 + 3*dh^2)   in GF(2^2)                     stages 4 and 5
//   i = 1/d = {dh*e, (dh + dl)*e}   in GF(2^4)                     stages 6 and 7
//   b = 1/t = {h*i, (h + l)*i}      in GF(2^8)                     stage 8
// Stage 9 is the state register of the core. The input has to stay stable for the whole round,
// and one value needs 18 fresh random bits.
//
// A multiplier may only get operands that depend on different register bits. The shorter formula
// d = l*(h + l) + 10*h^2 gives the same number, but a cross term of it sees both shares of l.
module masked_sbox #(parameter REG = 1) (
    input  wire        clk,
    input  wire [7:0]  en,      // one enable per register stage
    input  wire [7:0]  xa, xb,
    input  wire [17:0] z,       // fresh random bits
    output wire [7:0]  ya, yb
);
    `include "gf_tower.vh"

    // linear maps work on each share alone
    wire [7:0] ta, tb;
    share_reg #(.W(8), .REG(REG)) reg_ta (.clk(clk), .en(en[0]), .d(to_tower(xa)), .q(ta));
    share_reg #(.W(8), .REG(REG)) reg_tb (.clk(clk), .en(en[0]), .d(to_tower(xb)), .q(tb));
    wire [3:0] ha  = ta[7:4];
    wire [3:0] hb  = tb[7:4];
    wire [3:0] la  = ta[3:0];
    wire [3:0] lb  = tb[3:0];
    wire [3:0] hla = ha ^ la;
    wire [3:0] hlb = hb ^ lb;

    wire [3:0] m1a, m1b, da, db;
    dom_mul   #(.W(4), .REG(REG)) mul1 (.clk(clk), .en(en[1]), .fa(la), .fb(lb), .ga(ha), .gb(hb),
                                        .z(z[3:0]), .qa(m1a), .qb(m1b));
    share_reg #(.W(4), .REG(REG)) reg_da (.clk(clk), .en(en[2]), .d(m1a ^ gf16_sq(la) ^ gf16_sq10(ha)), .q(da));
    share_reg #(.W(4), .REG(REG)) reg_db (.clk(clk), .en(en[2]), .d(m1b ^ gf16_sq(lb) ^ gf16_sq10(hb)), .q(db));

    wire [1:0] dhla = da[3:2] ^ da[1:0];
    wire [1:0] dhlb = db[3:2] ^ db[1:0];
    wire [1:0] m2a, m2b, ea, eb;
    dom_mul   #(.W(2), .REG(REG)) mul2 (.clk(clk), .en(en[3]), .fa(da[1:0]), .fb(db[1:0]), .ga(da[3:2]), .gb(db[3:2]),
                                        .z(z[5:4]), .qa(m2a), .qb(m2b));
    // in GF(2^2) the inverse is the square
    share_reg #(.W(2), .REG(REG)) reg_ea (.clk(clk), .en(en[4]), .q(ea),
                                          .d(gf4_sq(m2a ^ gf4_sq(da[1:0]) ^ gf4_sq3(da[3:2]))));
    share_reg #(.W(2), .REG(REG)) reg_eb (.clk(clk), .en(en[4]), .q(eb),
                                          .d(gf4_sq(m2b ^ gf4_sq(db[1:0]) ^ gf4_sq3(db[3:2]))));

    wire [3:0] m3a, m3b, ia, ib;
    dom_mul   #(.W(2), .REG(REG)) mul3h (.clk(clk), .en(en[5]), .fa(da[3:2]), .fb(db[3:2]), .ga(ea), .gb(eb),
                                         .z(z[7:6]), .qa(m3a[3:2]), .qb(m3b[3:2]));
    dom_mul   #(.W(2), .REG(REG)) mul3l (.clk(clk), .en(en[5]), .fa(dhla), .fb(dhlb), .ga(ea), .gb(eb),
                                         .z(z[9:8]), .qa(m3a[1:0]), .qb(m3b[1:0]));
    share_reg #(.W(4), .REG(REG)) reg_ia (.clk(clk), .en(en[6]), .d(m3a), .q(ia));
    share_reg #(.W(4), .REG(REG)) reg_ib (.clk(clk), .en(en[6]), .d(m3b), .q(ib));

    wire [7:0] ba, bb;
    dom_mul   #(.W(4), .REG(REG)) mul4h (.clk(clk), .en(en[7]), .fa(ha), .fb(hb), .ga(ia), .gb(ib),
                                         .z(z[13:10]), .qa(ba[7:4]), .qb(bb[7:4]));
    dom_mul   #(.W(4), .REG(REG)) mul4l (.clk(clk), .en(en[7]), .fa(hla), .fb(hlb), .ga(ia), .gb(ib),
                                         .z(z[17:14]), .qa(ba[3:0]), .qb(bb[3:0]));

    assign ya = from_tower(ba) ^ 8'h63;   // a constant goes to one share only
    assign yb = from_tower(bb);
endmodule
`default_nettype wire
