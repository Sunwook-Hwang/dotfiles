#pragma once
#include <systemc.h>

static const int DATA_W = 16;
const unsigned LANES = 4;

/* class-style module, nested template spacing, multiple declarators, port arrays,
   constant widths, pointer instance, out-of-line constructor, positional comment noise */
struct Lane : public sc_module {
    sc_in<sc_uint<DATA_W> > din, din2;
    sc_out<sc_bv<DATA_W> > dout;
    sc_in<bool> valid;
    sc_out<bool> ready;

    SC_CTOR(Lane) {}
};

class Fabric : public sc_core::sc_module {
public:
    sc_core::sc_in_clk clk;
    sc_in<bool> irq[LANES];
    sc_in<sc_lv<8> > cfg;
    sc_out<sc_uint<DATA_W> > status;
    sc_fifo_in<int> cmd_in;
    sc_fifo_out<int> rsp_out;
    sc_inout<bool> gpio, gpio2;

    Lane* lane0;
    Lane lane1;
    sc_signal<sc_uint<DATA_W> > lane_bus;
    sc_signal<bool> lane_ready, lane_valid;

    Fabric(sc_module_name name);
};
