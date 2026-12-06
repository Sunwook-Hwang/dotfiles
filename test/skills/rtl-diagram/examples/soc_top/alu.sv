module Alu (
    input  logic [7:0] a,
    input  logic [7:0] b,
    input  logic [1:0] op,
    output logic [7:0] result,
    output logic       zero
);
    always_comb begin
        case (op)
            2'd0:    result = a + b;
            2'd1:    result = a - b;
            2'd2:    result = a & b;
            default: result = a | b;
        endcase
        zero = (result == 8'd0);
    end
endmodule
