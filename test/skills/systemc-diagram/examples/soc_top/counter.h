#pragma once
#include <systemc.h>

SC_MODULE(Counter) {
    sc_in_clk clk;
    sc_in<bool> rst;
    sc_in<bool> en;
    sc_out<sc_uint<8> > count;

    void tick() {
        if (rst.read()) {
            value = 0;
        } else if (en.read()) {
            value = value + 1;
        }
        count.write(value);
    }

    SC_CTOR(Counter) : value(0) {
        SC_METHOD(tick);
        sensitive << clk.pos();
    }

private:
    sc_uint<8> value;
};
