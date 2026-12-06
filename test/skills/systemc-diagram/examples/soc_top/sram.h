#pragma once
#include <systemc.h>

SC_MODULE(Sram) {
    sc_in_clk clk;
    sc_in<bool> we;
    sc_in<sc_uint<8> > addr;
    sc_in<sc_uint<8> > wdata;
    sc_out<sc_uint<8> > rdata;

    void access() {
        unsigned idx = addr.read().to_uint();
        rdata.write(mem[idx]);
        if (we.read()) {
            mem[idx] = wdata.read();
        }
    }

    SC_CTOR(Sram) {
        SC_METHOD(access);
        sensitive << clk.pos();
    }

private:
    sc_uint<8> mem[256];
};
