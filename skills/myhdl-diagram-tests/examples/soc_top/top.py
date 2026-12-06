from myhdl import block, Signal, intbv
from counter import Counter
from alu import Alu
from regfile import RegFile
from sram import Sram


@block
def Top(clk, rst, start, op, waddr, raddr, mem_we, result, zero, mem_rdata, dbg_bus):
    cnt_val = Signal(intbv(0)[8:])
    rf_rdata = Signal(intbv(0)[8:])

    u_cnt = Counter(clk, rst, start, cnt_val)
    u_alu = Alu(cnt_val, rf_rdata, op, result, zero)
    u_rf = RegFile(
        clk=clk,
        we=start,
        waddr=waddr,
        raddr=raddr,
        wdata=cnt_val,
        rdata=rf_rdata,
        dbg=dbg_bus,
    )
    u_mem = Sram(
        clk=clk,
        we=mem_we,
        addr=cnt_val,
        wdata=result,
        rdata=mem_rdata,
    )

    return u_cnt, u_alu, u_rf, u_mem
