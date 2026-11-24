module full_adder(
    input a,b,cin,
    output sum,
    output carry
    );
    wire s1,c1,c2;
    half_adder ha1(.a(a),.b(b),.s(s1),.c(c1));
    half_adder ha2(.a(s1),.b(cin),.s(sum),.c(c2));
    assign carry = c1|c2;
endmodule
