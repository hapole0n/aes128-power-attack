// Arithmetic of the masked S-box in the tower field GF(((2^2)^2)^2). Include inside a module.
//   GF(2^2): w^2 = w + 1      GF(2^4): x^2 = x + 3      GF(2^8): y^2 = y + 10
// The constants and both matrices come from src/aesleak/tower.py, a test compares them.

function [1:0] gf4_mul(input [1:0] f, input [1:0] g);
    gf4_mul = {(f[1] & g[0]) ^ (f[0] & g[1]) ^ (f[1] & g[1]), (f[0] & g[0]) ^ (f[1] & g[1])};
endfunction

// f^2, which is also 1/f in GF(2^2)
function [1:0] gf4_sq(input [1:0] f);
    gf4_sq = {f[1], f[1] ^ f[0]};
endfunction

// 3 * f^2 in GF(2^2)
function [1:0] gf4_sq3(input [1:0] f);
    gf4_sq3 = {f[1] ^ f[0], f[0]};
endfunction

function [3:0] gf16_mul(input [3:0] f, input [3:0] g);
    reg [1:0] hh;
    begin
        hh       = gf4_mul(f[3:2], g[3:2]);
        gf16_mul = {gf4_mul(f[3:2], g[1:0]) ^ gf4_mul(f[1:0], g[3:2]) ^ hh,
                    gf4_mul(f[1:0], g[1:0]) ^ {hh[0], hh[1] ^ hh[0]}};
    end
endfunction

// f^2 in GF(2^4)
function [3:0] gf16_sq(input [3:0] f);
    gf16_sq = {f[3], f[3] ^ f[2], f[3] ^ f[2] ^ f[1], f[2] ^ f[1] ^ f[0]};
endfunction

// 10 * f^2 in GF(2^4)
function [3:0] gf16_sq10(input [3:0] f);
    gf16_sq10 = {f[3] ^ f[0], f[3] ^ f[2] ^ f[1], f[0], f[1]};
endfunction

// AES field -> tower field
function [7:0] to_tower(input [7:0] f);
    to_tower = {f[7] ^ f[5],
                f[6] ^ f[5] ^ f[4] ^ f[3] ^ f[2] ^ f[1],
                f[7] ^ f[5] ^ f[3] ^ f[2],
                f[1],
                f[4] ^ f[2],
                f[7] ^ f[2],
                f[7] ^ f[1],
                f[6] ^ f[5] ^ f[1] ^ f[0]};
endfunction

// tower field -> AES field together with the matrix of the affine map (without the constant 63)
function [7:0] from_tower(input [7:0] f);
    from_tower = {f[6] ^ f[4] ^ f[2],
                  f[6] ^ f[4],
                  f[5] ^ f[4] ^ f[3] ^ f[2],
                  f[6] ^ f[4] ^ f[0],
                  f[6] ^ f[4] ^ f[3] ^ f[2] ^ f[0],
                  f[7] ^ f[4] ^ f[2] ^ f[1] ^ f[0],
                  f[4] ^ f[1] ^ f[0],
                  f[4] ^ f[3] ^ f[2] ^ f[0]};
endfunction
