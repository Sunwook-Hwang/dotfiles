from myhdl import block, always, Signal, intbv


@block
def Sram(clk, we, addr, wdata, rdata):
    mem = [Signal(intbv(0)[8:]) for _ in range(256)]

    @always(clk.posedge)
    def access():
        rdata.next = mem[int(addr)]
        if we:
            mem[int(addr)].next = wdata

    return access
