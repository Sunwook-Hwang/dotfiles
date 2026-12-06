module RegFile (
    input  logic       clk,
    input  logic       we,
    input  logic [1:0] waddr,
    input  logic [1:0] raddr,
    input  logic [7:0] wdata,
    output logic [7:0] rdata,
    inout  wire  [7:0] dbg
);
    logic [7:0] regs [0:3];
    always_ff @(posedge clk) begin
        rdata <= regs[raddr];
        if (we)
            regs[waddr] <= wdata;
    end
    assign dbg = we ? rdata : 8'bz;
endmodule
