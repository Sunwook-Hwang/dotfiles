module Lane #(
    parameter int DATA_W = 16
) (
    input  logic [DATA_W-1:0] din,
    input  logic [DATA_W-1:0] din2,
    output logic [DATA_W-1:0] dout,
    input  logic              valid,
    output logic              ready
);
    assign dout  = din ^ din2;
    assign ready = valid;
endmodule

module Fabric #(
    parameter int DATA_W = 16,
    parameter int LANES  = 4
) (
    input  logic              clk,
    input  logic              irq [0:LANES-1],
    input  logic [7:0]        cfg,
    output logic [DATA_W-1:0] status,
    input  logic [31:0]       cmd_in,
    output logic [31:0]       rsp_out,
    inout  wire               gpio,
    inout  wire               gpio2
);
    logic [DATA_W-1:0] lane_bus;
    logic              lane_ready;
    logic              lane_valid;

    Lane #(.DATA_W(DATA_W)) lane0 (
        .din   (lane_bus),
        .din2  (lane_bus),
        .dout  (status),
        .valid (lane_valid),
        .ready (lane_ready)
    );

    Lane #(.DATA_W(DATA_W)) lane1 (
        .din   (lane_bus),
        .valid (lane_valid),
        .ready (lane_ready)
    );
endmodule
