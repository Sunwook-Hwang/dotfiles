#pragma once
#include <systemc.h>

SC_MODULE(RegFile) {
    sc_in_clk clk;
    sc_in<bool> we;
    sc_in<sc_uint<2> > waddr, raddr;
    sc_in<sc_uint<8> > wdata;
    sc_out<sc_uint<8> > rdata;
    sc_inout<sc_lv<8> > dbg;

    void access() {
        rdata.write(regs[raddr.read().to_uint()]);
        if (we.read()) {
            regs[waddr.read().to_uint()] = wdata.read();
        }
    }

    void drive_dbg() {
        dbg.write(we.read() ? sc_lv<8>(rdata.read()) : sc_lv<8>("ZZZZZZZZ"));
    }

    SC_CTOR(RegFile) {
        SC_METHOD(access);
        sensitive << clk.pos();
        SC_METHOD(drive_dbg);
        sensitive << we << rdata;
    }

private:
    sc_uint<8> regs[4];
};
