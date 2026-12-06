#include <systemc.h>
#include "top.h"

int sc_main(int, char*[]) {
    sc_clock clk("clk", 10, SC_NS);
    sc_signal<bool> rst, start, mem_we, zero;
    sc_signal<sc_uint<2> > op, waddr, raddr;
    sc_signal<sc_uint<8> > result, mem_rdata;
    sc_signal_rv<8> dbg_bus;

    Top dut("dut");
    dut.clk(clk);
    dut.rst(rst);
    dut.start(start);
    dut.op(op);
    dut.waddr(waddr);
    dut.raddr(raddr);
    dut.mem_we(mem_we);
    dut.result(result);
    dut.zero(zero);
    dut.mem_rdata(mem_rdata);
    dut.dbg_bus(dbg_bus);

    sc_start(100, SC_NS);
    return 0;
}
