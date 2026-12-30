package npu_pkg;
  typedef struct packed { logic [31:0] addr; logic [7:0] len; } req_t;
  typedef enum logic [1:0] {IDLE, RUN, DONE} state_e;
endpackage
interface axis_if #(parameter W=64); logic valid; logic ready; logic [W-1:0] data;
  modport m(output valid, data, input ready); modport s(input valid, data, output ready);
endinterface
module fifo #(parameter DEPTH=16, parameter W=64, localparam AW=$clog2(DEPTH)) (
  input  logic clk, rst_n,
  input  logic push, input logic [W-1:0] din, output logic full,
  input  logic pop, output logic [W-1:0] dout, output logic empty,
  output logic [AW:0] level);
endmodule
module dma import npu_pkg::*; (
  input logic clk, input logic rst_n,
  input npu_pkg::req_t req, input logic req_valid, output logic req_ready,
  output state_e state,
  output logic [63:0] m_data, output logic m_valid, input logic m_ready);
endmodule
module pe #(parameter DW=8) (
  input logic clk, rst_n, input logic en,
  input logic signed [DW-1:0] a, w, input logic signed [31:0] psum_in,
  output logic signed [31:0] psum_out);
endmodule
module pe_array #(parameter N=4) (
  input logic clk, rst_n, en, input logic [N-1:0][7:0] a, w,
  output logic signed [N-1:0][31:0] psum);
  logic [31:0] chain [N+1];
  for (genvar i=0;i<N;i++) begin : g_pe
    pe #(.DW(8)) u_pe (.clk, .rst_n, .en, .a(a[i]), .w(w[i]), .psum_in(chain[i]), .psum_out(chain[i+1]));
  end
endmodule
module npu_top import npu_pkg::*; #(parameter N=4) (
  input logic clk, rst_n, input req_t req, input logic req_valid, output logic req_ready,
  axis_if.m m_axis,
  output logic irq, output logic [31:0] result);
  state_e st;
  logic [63:0] dma_data, f_data; logic dma_valid, f_full, f_empty; logic [4:0] f_level;
  logic [N-1:0][31:0] psum; logic en;
  dma u_dma (.clk(clk), .rst_n(rst_n), .req(req), .req_valid(req_valid), .req_ready(req_ready),
    .state(st), .m_data(dma_data), .m_valid(dma_valid), .m_ready(~f_full));
  fifo #(.DEPTH(16), .W($bits(dma_data))) u_fifo (.clk, .rst_n, .push(dma_valid & ~f_full), .din(dma_data),
    .full(f_full), .pop(en), .dout(f_data), .empty(f_empty), .level(f_level));
  assign en = ~f_empty;
  pe_array #(.N(N)) u_pe (.clk, .rst_n, .en, .a(f_data[31:0]), .w(f_data[63:32]), .psum(psum));
  sram_macro_256x32 u_sram (.CLK(clk), .CEN(en), .D(psum[0]), .Q(result));
  assign irq = (st == DONE);
endmodule
