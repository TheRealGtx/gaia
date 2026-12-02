#include <Arduino.h>
#include "led.h"
#include "config.h"

// led pins already defined by Arduino (the rgb pins are integrated on the board)
static const int RGB_PINS[6] = {LED3_R, LED3_G, LED3_B, LED4_R, LED4_G, LED4_B};

void LedTask::init(int period) {
    Task::init(period);

    for (int i = 0; i < 6; i++) {
        pinMode(RGB_PINS[i], OUTPUT);
    }

    state = L0;
    current = -1;
    this->set(C_WHITE);
}

// leds are active on low
void LedTask::write(bool red, bool green, bool blue) {
    digitalWrite(LED3_R, red ? LOW : HIGH);
    digitalWrite(LED4_R, red ? LOW : HIGH);
    digitalWrite(LED3_G, green ? LOW : HIGH);
    digitalWrite(LED4_G, green ? LOW : HIGH);
    digitalWrite(LED3_B, blue ? LOW : HIGH);
    digitalWrite(LED4_B, blue ? LOW : HIGH);
}

void LedTask::set(int colour) {
    if (colour == current) {
        return;
    }

    current = colour;

    switch (colour) {
        case C_RED:
            this->write(true, false, false);
            break;
        case C_GREEN:
            this->write(false, true, false); 
            break;
        case C_AMBER:
            this->write(true, true, false); 
            break;
        case C_BLUE:
            this->write(false, false, true);  
            break;
        case C_WHITE:
            this->write(true, true, true);  
            break;
        default:
            this->write(false, false, false); 
            break;
    }
}

int LedTask::colour(NetState net) {
    if (net.alert || net.dist == 0) {
        return C_RED;
    }
    if (net.dist == 1) {
        return C_AMBER;
    }
    if (net.dist < UNKNOWN) {
        return C_GREEN;
    }
    return C_BLUE;
}

void LedTask::tick() {
    switch (state) {
        case L0:
            if (st->mode == NETWORK) {
                this->set(colour(netSnapshot(st))); // sets the colour computed in colour using the current state (retrieved from netSnapshot)
                state = L1;
            }
            else if (st->mode == FAILSAFE_ALARM) {
                this->set(C_RED);
                state = L2;
            }
            break;
        case L1:
            if (st->mode != NETWORK) {
                this->set(C_WHITE);
                state = L0;
            }
            else {
                this->set(colour(netSnapshot(st)));
            }
            break;
        case L2:
            if (st->mode == FAILSAFE_QUIET) {
                this->set(C_WHITE);
                state = L0;
            }
            else if (st->mode == NETWORK) {
                this->set(colour(netSnapshot(st)));
                state = L1;
            }
            else {
                this->set(current == C_RED ? C_OFF : C_RED);   // blink
            }
            break;
    }
}