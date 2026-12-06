#include "edge.h"

// lane2.bogus(lane_bus);  commented out, must not become a binding
Fabric::Fabric(sc_module_name name) : sc_module(name), lane1("lane1") {
    lane0 = new Lane("lane0");
    lane0->din(lane_bus);
    lane0->din2(lane_bus);
    lane0->dout.bind(status);
    lane0->valid(lane_valid);
    lane0->ready(lane_ready);

    lane1.din(lane_bus);
    lane1.valid(lane_valid);
    lane1.ready(lane_ready);
}
