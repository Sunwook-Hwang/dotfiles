from myhdl import block, always_comb, intbv


@block
def Alu(a, b, op, result, zero):
    @always_comb
    def compute():
        r = intbv(0)[8:]
        if op == 0:
            r[:] = (a + b) & 0xFF
        elif op == 1:
            r[:] = (a - b) & 0xFF
        elif op == 2:
            r[:] = a & b
        else:
            r[:] = a | b
        result.next = r
        zero.next = (r == 0)

    return compute
