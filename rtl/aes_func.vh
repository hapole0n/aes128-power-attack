// Linear functions of AES shared by both cores. Include inside a module.

// multiplication by 2 in GF(2^8) modulo x^8 + x^4 + x^3 + x + 1
function [7:0] xtime(input [7:0] x);
    xtime = {x[6:0], 1'b0} ^ (x[7] ? 8'h1b : 8'h00);
endfunction

// MixColumns for one column, byte 0 in bits [31:24]
function [31:0] mixcol(input [31:0] c);
    reg [7:0] a0, a1, a2, a3, t;
    begin
        {a0, a1, a2, a3} = c;
        t = a0 ^ a1 ^ a2 ^ a3;
        mixcol = {a0 ^ t ^ xtime(a0 ^ a1), a1 ^ t ^ xtime(a1 ^ a2),
                  a2 ^ t ^ xtime(a2 ^ a3), a3 ^ t ^ xtime(a3 ^ a0)};
    end
endfunction
