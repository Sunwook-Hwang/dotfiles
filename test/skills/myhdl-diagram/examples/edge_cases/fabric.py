from myhdl import block, always_comb, Signal, modbv, intbv, TristateSignal

DATA_W = 16
LANES = 4


@block
def Lane(din, din2, dout, valid, ready, WIDTH=16):
    @always_comb
    def logic():
        dout.next = din ^ din2
        ready.next = valid

    return logic


@block
def Fabric(clk, irq, cfg, status, cmd_in, rsp_out, gpio, gpio2):
    lane_bus = Signal(modbv(0)[DATA_W:])
    lane_ready = Signal(bool(0))
    lane_valid = Signal(bool(0))

    lane0 = Lane(
        din=lane_bus,
        din2=lane_bus,
        dout=status,
        valid=lane_valid,
        ready=lane_ready,
    )
    lane1 = Lane(
        din=lane_bus,
        valid=lane_valid,
        ready=lane_ready,
    )

    @always_comb
    def pass_rsp():
        rsp_out.next = cmd_in

    return lane0, lane1, pass_rsp


def tb_fabric():
    clk = Signal(bool(0))
    irq = [Signal(bool(0)) for _ in range(LANES)]
    cfg = Signal(intbv(0, min=0, max=256))
    status = Signal(intbv(0)[DATA_W:])
    cmd_in = Signal(intbv(0)[32:])
    rsp_out = Signal(intbv(0)[32:])
    gpio = TristateSignal(bool(0))
    gpio2 = TristateSignal(bool(0))

    dut = Fabric(clk, irq, cfg, status, cmd_in, rsp_out, gpio, gpio2)
    return dut
