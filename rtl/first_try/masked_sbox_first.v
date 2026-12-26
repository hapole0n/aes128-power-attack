`default_nettype none
// The first version of masked_sbox.v. Do not use it: it is kept because it is wrong in an instructive way.
//
// It computes the right values, and the whole core built from it (aes128_masked_first.v) passes the statistical
// leakage test. "aesleak probe" still finds 26 wires that can show the secret for a moment:
//   - mul1 multiplies l by h + l. Both operands depend on l, so a cross term sees both shares of l.
//   - there is no register behind the change of basis, so the cross terms see the raw input bits of both shares.
//   - mul2 repeats the first mistake with dl and dh + dl.
module masked_sbox_first (
    input  wire        clk,
    input  wire [6:0]  en,
    input  wire [7:0]  xa, xb,
    input  wire [17:0] z,
    output wire [7:0]  ya, yb
);
    `include "gf_tower.vh"

    wire [7:0] ta  = to_tower(xa);
    wire [7:0] tb  = to_tower(xb);
    wire [3:0] ha  = ta[7:4];
    wire [3:0] hb  = tb[7:4];
    wire [3:0] hla = ta[7:4] ^ ta[3:0];
    wire [3:0] hlb = tb[7:4] ^ tb[3:0];

    wire [3:0] m1a, m1b, da, db;
    dom_mul   #(.W(4)) mul1 (.clk(clk), .en(en[0]), .fa(ta[3:0]), .fb(tb[3:0]), .ga(hla), .gb(hlb),
                             .z(z[3:0]), .qa(m1a), .qb(m1b));
    share_reg #(.W(4)) reg_da (.clk(clk), .en(en[1]), .d(m1a ^ gf16_sq10(ha)), .q(da));
    share_reg #(.W(4)) reg_db (.clk(clk), .en(en[1]), .d(m1b ^ gf16_sq10(hb)), .q(db));

    wire [1:0] dhla = da[3:2] ^ da[1:0];
    wire [1:0] dhlb = db[3:2] ^ db[1:0];
    wire [1:0] m2a, m2b, ea, eb;
    dom_mul   #(.W(2)) mul2 (.clk(clk), .en(en[2]), .fa(da[1:0]), .fb(db[1:0]), .ga(dhla), .gb(dhlb),
                             .z(z[5:4]), .qa(m2a), .qb(m2b));
    share_reg #(.W(2)) reg_ea (.clk(clk), .en(en[3]), .d(gf4_sq(m2a ^ gf4_sq3(da[3:2]))), .q(ea));
    share_reg #(.W(2)) reg_eb (.clk(clk), .en(en[3]), .d(gf4_sq(m2b ^ gf4_sq3(db[3:2]))), .q(eb));

    wire [3:0] m3a, m3b, ia, ib;
    dom_mul   #(.W(2)) mul3h (.clk(clk), .en(en[4]), .fa(da[3:2]), .fb(db[3:2]), .ga(ea), .gb(eb),
                              .z(z[7:6]), .qa(m3a[3:2]), .qb(m3b[3:2]));
    dom_mul   #(.W(2)) mul3l (.clk(clk), .en(en[4]), .fa(dhla), .fb(dhlb), .ga(ea), .gb(eb),
                              .z(z[9:8]), .qa(m3a[1:0]), .qb(m3b[1:0]));
    share_reg #(.W(4)) reg_ia (.clk(clk), .en(en[5]), .d(m3a), .q(ia));
    share_reg #(.W(4)) reg_ib (.clk(clk), .en(en[5]), .d(m3b), .q(ib));

    wire [7:0] ba, bb;
    dom_mul   #(.W(4)) mul4h (.clk(clk), .en(en[6]), .fa(ha), .fb(hb), .ga(ia), .gb(ib),
                              .z(z[13:10]), .qa(ba[7:4]), .qb(bb[7:4]));
    dom_mul   #(.W(4)) mul4l (.clk(clk), .en(en[6]), .fa(hla), .fb(hlb), .ga(ia), .gb(ib),
                              .z(z[17:14]), .qa(ba[3:0]), .qb(bb[3:0]));

    assign ya = from_tower(ba) ^ 8'h63;
    assign yb = from_tower(bb);
endmodule
`default_nettype wire
