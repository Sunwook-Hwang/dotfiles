from myhdl import block, always, always_comb, Signal, intbv


@block
def RegFile(clk, we, waddr, raddr, wdata, rdata, dbg):
    regs = [Signal(intbv(0)[8:]) for _ in range(4)]
    dbg_drv = dbg.driver()

    @always(clk.posedge)
    def access():
        rdata.next = regs[int(raddr)]
        if we:
            regs[int(waddr)].next = wdata

    @always_comb
    def drive_dbg():
        dbg_drv.next = rdata if we else None

    return access, drive_dbg
