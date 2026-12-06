from myhdl import Signal, ResetSignal, TristateSignal, intbv
from top import Top


def testbench():
    clk = Signal(bool(0))
    rst = ResetSignal(0, active=1, isasync=False)
    start = Signal(bool(0))
    op = Signal(intbv(0)[2:])
    waddr = Signal(intbv(0)[2:])
    raddr = Signal(intbv(0)[2:])
    mem_we = Signal(bool(0))
    result = Signal(intbv(0)[8:])
    zero = Signal(bool(0))
    mem_rdata = Signal(intbv(0)[8:])
    dbg_bus = TristateSignal(intbv(0)[8:])

    dut = Top(clk, rst, start, op, waddr, raddr, mem_we, result, zero, mem_rdata, dbg_bus)
    return dut
