#include <Arduino.h>
#include "timer.h"

void Timer::setupPeriod(int period) {
    this->period = period;
    lastTick = millis();
}

// we need to use delay() instead of busy waiting to allow the bridge callbacks. Also, Arduino UNO Q doesn't have MsTimer2.
void Timer::waitForNextTick() {
    unsigned long waited = millis() - lastTick;
    if (waited < (unsigned long)period) {
        delay(period - waited);
    }
    lastTick += period;
}