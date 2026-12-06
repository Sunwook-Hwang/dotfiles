#pragma once
#include <systemc.h>
#include "counter.h"
#include "alu.h"
#include "regfile.h"
#include "sram.h"

SC_MODULE(Top) {
    sc_in_clk clk;
    sc_in<bool> rst;
    sc_in<bool> start;
    sc_in<sc_uint<2> > op;
    sc_in<sc_uint<2> > waddr;
    sc_in<sc_uint<2> > raddr;
    sc_in<bool> mem_we;
    sc_out<sc_uint<8> > result;
    sc_out<bool> zero;
    sc_out<sc_uint<8> > mem_rdata;
    sc_inout<sc_lv<8> > dbg_bus;

    Counter u_cnt;
    Alu u_alu;
    RegFile u_rf;
    Sram u_mem;

    sc_signal<sc_uint<8> > cnt_val;
    sc_signal<sc_uint<8> > rf_rdata;

    SC_CTOR(Top) : u_cnt("u_cnt"), u_alu("u_alu"), u_rf("u_rf"), u_mem("u_mem") {
        u_cnt.clk(clk);
        u_cnt.rst(rst);
        u_cnt.en(start);
        u_cnt.count(cnt_val);

        u_alu.a(cnt_val);
        u_alu.b(rf_rdata);
        u_alu.op(op);
        u_alu.result(result);
        u_alu.zero(zero);

        u_rf.clk(clk);
        u_rf.we(start);
        u_rf.waddr(waddr);
        u_rf.raddr(raddr);
        u_rf.wdata(cnt_val);
        u_rf.rdata(rf_rdata);
        u_rf.dbg(dbg_bus);

        u_mem.clk(clk);
        u_mem.we(mem_we);
        u_mem.addr(cnt_val);
        u_mem.wdata(result);
        u_mem.rdata(mem_rdata);
    }
};
