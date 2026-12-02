#ifndef __SHARED__
#define __SHARED__

#include <Arduino.h>
#include "config.h"

enum Mode { NETWORK, FAILSAFE_QUIET, FAILSAFE_ALARM };

struct NetState {               // written by show_state
    int dist;                   // 0 = hazard here, 1-98 = hops, 99 = no hazard known
    int dir;                    // -1 left, 0 none, +1 right
    bool alert;
};

struct SystemState {
    float temp, hum;
    bool valid;
    unsigned long lastContact;  // 0 = never
    NetState net;
    Mode mode;
};

NetState netSnapshot(SystemState* st);

unsigned long lastContactSnapshot(SystemState* st);

#endif