from myhdl import block, always, always_comb, Signal, intbv


@block
def Counter(clk, rst, en, count):
    value = Signal(intbv(0)[8:])

    @always(clk.posedge)
    def tick():
        if rst:
            value.next = 0
        elif en:
            value.next = (value + 1) & 0xFF

    @always_comb
    def drive_out():
        count.next = value

    return tick, drive_out
