# Hardware Block Diagram Principles

Compiled from **IEEE Std 91 / IEC 60617-12** and standard **ASIC/FPGA microarchitecture** drafting guidelines.

## 1. Signal Flow & Orientation
- **Left-to-right primary flow**: inputs and sources enter on the left; outputs and sinks exit on the right.
- **Feedback loops**: route cleanly around the outside (top/bottom channel) back into a left-side input pin; never run wires through blocks.
- **Strictly orthogonal routing**: horizontal and vertical segments only.

## 2. Wire Crossings & Junctions
- **No 4-way (`+`) junctions**: never imply a connection where two lines cross.
- **T-junction rule**: every connected branch uses a staggered T-junction with a filled junction dot; crossing wires with no dot are strictly unconnected.

## 3. Buses, Clocks, Resets & Active-Low
- **Bus slash (`/N`)**: multi-bit vectors (`width > 1`) use a heavy line (`2.8px`) with a diagonal slash `/` and bit-width `/N`. 1-bit scalars use a thin line (`1.4px`).
- **Clock (`▶`)**: green wire + interior-pointing triangle at the clock input pin.
- **Reset**: amber wire to separate global reset from datapath signals.
- **Active-low (`○`)**: hollow inversion bubble at the pin boundary for `*_n`, `*_b`, `n_*` signals.
- **External vs. internal connectivity (4-way distinction)**: direct external/block wires = solid line; ternary MUX pass-throughs = IEEE 91 `[N:1]` trapezoid symbol with solid wires per net; internal sequential/FSM nets = italic gray stub label (`internal` on unwired boundary ports, net name on child pins — never a red circle); truly unbound pins (`pin.net is None`) = red hollow circle.
- **Unconnected pins**: marked with a red hollow circle (never silently omitted).

## 4. Logical Pin Grouping (Top → Bottom inside each block)
1. **Clock & Reset** (`clk`, `rst`, `rst_n`)
2. **Control & Handshake** (`en`, `we`, `valid`, `ready`, `op`, `addr`, `cfg`)
3. **Data Payloads** (`a`, `b`, `din`, `wdata`, `count`, `rdata`, `result`, `dout`)
4. **Debug / Test / Sideband** (`dbg`, `jtag`, `scan`, `gpio`)

## 5. Multi-Clock Domains & CDC
- When a top module has **multiple clock domains**, visually distinguish blocks by their clock domain (subtle header tint).
- Signals crossing between blocks in **different clock domains** are highlighted as **CDC** (dashed magenta wire + `CDC` label) so async crossings stand out immediately.

## 6. Hierarchy, Naming & Legend
- **One abstraction level per diagram**: keep top-level diagrams at RTL module granularity; open dense submodules separately with `--top <Module>`.
- **Exact source naming**: keep exact case-sensitive port, signal, and instance names from code.
- **Legend & port-count table**: always include the wire/symbol legend and per-module `IN / OUT / INOUT / Total` table verified against source.
