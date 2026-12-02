#ifndef __BRIDGE__
#define __BRIDGE__

#include "shared.h"

void bridgeInit(SystemState* st);

// methods the Linux side calls through the Bridge (asynchronously)
float readTemp();   // returns the last valid temperature
float readHum();    // returns the last valid humidity
void showState(int dist, int dir, bool alert);  // network state, updates lastContact

#endif