module Counter (
    input  logic       clk,
    input  logic       rst,
    input  logic       en,
    output logic [7:0] count
);
    logic [7:0] value;
    always_ff @(posedge clk) begin
        if (rst)
            value <= 8'd0;
        else if (en)
            value <= value + 8'd1;
    end
    assign count = value;
endmodule
