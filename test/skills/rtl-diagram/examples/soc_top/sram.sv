module Sram (
    input  logic       clk,
    input  logic       we,
    input  logic [7:0] addr,
    input  logic [7:0] wdata,
    output logic [7:0] rdata
);
    logic [7:0] mem [0:255];
    always_ff @(posedge clk) begin
        rdata <= mem[addr];
        if (we)
            mem[addr] <= wdata;
    end
endmodule
