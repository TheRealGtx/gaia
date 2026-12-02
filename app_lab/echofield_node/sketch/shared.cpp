#include "shared.h"

// copies the state in NetState in an atomic operation, in order to always have coherent readings
NetState netSnapshot(SystemState* st) {
    noInterrupts();
    NetState net = st->net;
    interrupts();
    return net;
}

// reades the last contact in an atomic operation, in order to always have a coherent time
unsigned long lastContactSnapshot(SystemState* st) {
    noInterrupts();
    unsigned long t = st->lastContact;
    interrupts();
    return t;
}