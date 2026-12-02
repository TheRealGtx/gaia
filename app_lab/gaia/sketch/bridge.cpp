#include <Arduino_RouterBridge.h>
#include "bridge.h"

static SystemState* st;

// exposes the functions to the MPU via the Bridge
void bridgeInit(SystemState* state) {
    st = state;
    Bridge.begin();
    Bridge.provide("read_temp", readTemp);
    Bridge.provide("read_hum", readHum);
    Bridge.provide("show_state", showState);
}

float readTemp() {
    noInterrupts();
    float t = st->valid ? st->temp : NAN;   // using NAN to signal a broken sensor
    interrupts();
    return t;
}

float readHum() {
    noInterrupts();
    float h = st->valid ? st->hum : NAN;
    interrupts();
    return h;
}

void showState(int dist, int dir, bool alert) {
    unsigned long now = millis();

    if (dist < 0 || dist > UNKNOWN) {
        dist = UNKNOWN;
    }

    dir = (dir > 0) - (dir < 0);    // 1, 0 or -1

    noInterrupts();
    st->net.dist = dist;
    st->net.dir = dir;
    st->net.alert = alert;
    st->lastContact = now;
    interrupts();
}