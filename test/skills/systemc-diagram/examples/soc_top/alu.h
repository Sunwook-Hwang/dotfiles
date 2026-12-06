#pragma once
#include <systemc.h>

SC_MODULE(Alu) {
    sc_in<sc_uint<8> > a;
    sc_in<sc_uint<8> > b;
    sc_in<sc_uint<2> > op;
    sc_out<sc_uint<8> > result;
    sc_out<bool> zero;

    void compute() {
        sc_uint<8> r = 0;
        switch (op.read().to_uint()) {
            case 0: r = a.read() + b.read(); break;
            case 1: r = a.read() - b.read(); break;
            case 2: r = a.read() & b.read(); break;
            default: r = a.read() | b.read(); break;
        }
        result.write(r);
        zero.write(r == 0);
    }

    SC_CTOR(Alu) {
        SC_METHOD(compute);
        sensitive << a << b << op;
    }
};
