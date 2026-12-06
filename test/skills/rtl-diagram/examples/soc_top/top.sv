module Top (
    input  logic       clk,
    input  logic       rst,
    input  logic       start,
    input  logic [1:0] op,
    input  logic [1:0] waddr,
    input  logic [1:0] raddr,
    input  logic       mem_we,
    output logic [7:0] result,
    output logic       zero,
    output logic [7:0] mem_rdata,
    inout  wire  [7:0] dbg_bus
);
    logic [7:0] cnt_val;
    logic [7:0] rf_rdata;

    Counter u_cnt (
        .clk   (clk),
        .rst   (rst),
        .en    (start),
        .count (cnt_val)
    );

    Alu u_alu (
        .a      (cnt_val),
        .b      (rf_rdata),
        .op     (op),
        .result (result),
        .zero   (zero)
    );

    RegFile u_rf (
        .clk   (clk),
        .we    (start),
        .waddr (waddr),
        .raddr (raddr),
        .wdata (cnt_val),
        .rdata (rf_rdata),
        .dbg   (dbg_bus)
    );

    Sram u_mem (
        .clk   (clk),
        .we    (mem_we),
        .addr  (cnt_val),
        .wdata (result),
        .rdata (mem_rdata)
    );
endmodule
