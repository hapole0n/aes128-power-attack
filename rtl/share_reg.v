`default_nettype none
// A register with enable. With REG = 0 it is only a wire.
module share_reg #(parameter W = 4, parameter REG = 1) (
    /* verilator lint_off UNUSEDSIGNAL */
    input  wire         clk, en,
    /* verilator lint_on UNUSEDSIGNAL */
    input  wire [W-1:0] d,
    output wire [W-1:0] q
);
    generate
        if (REG != 0) begin : ff
            reg [W-1:0] value;
            always @(posedge clk) if (en) value <= d;
            assign q = value;
        end else begin : through
            assign q = d;
        end
    endgenerate
endmodule
`default_nettype wire
