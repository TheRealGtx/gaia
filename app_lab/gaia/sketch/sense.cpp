#include <Arduino.h>
#include "sense.h"
#include "config.h"

void SenseTask::init(int period) {
    Task::init(period);
    Modulino.begin();
    thermo.begin();
    state = SN0;
    errors = 0;
}

// critical section so the bridge doesn't read partially updated data
void SenseTask::read(float temp, float hum) {
    noInterrupts();
    st->temp = temp;
    st->hum = hum;
    st->valid = true;
    interrupts();
}

void SenseTask::invalidate() {
    noInterrupts();
    st->valid = false;
    interrupts();
}

void SenseTask::tick() {
    float temp = thermo.getTemperature();
    float hum = thermo.getHumidity();
    bool ok = isfinite(temp) && isfinite(hum) && temp >= MIN_TEMP && temp <= MAX_TEMP;

    switch (state) {
        case SN0:
            if (ok) {
                this->read(temp, hum);
                errors = 0;
            }
            else if (errors < MAX_ERRORS - 1) {
                errors++;
            }
            else {
                this->invalidate();
                state = SN1;
            }
            break;
        case SN1:
            if (ok) {
                this->read(temp, hum);
                errors = 0;
                state = SN0;
            }
            break;
    }
}