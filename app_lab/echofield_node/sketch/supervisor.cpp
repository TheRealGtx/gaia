#include <Arduino.h>
#include "supervisor.h"
#include "config.h"

void SupervisorTask::init(int period) {
    Task::init(period);
    state = SV0;
    st->mode = FAILSAFE_QUIET;
}

void SupervisorTask::tick() {
    unsigned long last = lastContactSnapshot(st);   // reads time of last contact
    bool contact = last != 0 && millis() - last < CONTACT_TIMEOUT;

    switch (state) {
        case SV0:
            if (contact) {
                state = SV1;
                st->mode = NETWORK;
            }
            else if (st->valid && st->temp >= ALARM_ON_TEMP) {  // trigger alarm
                state = SV2;
                st->mode = FAILSAFE_ALARM;
            }
            break;
        case SV1:
            if (!contact) {
                state = SV0;
                st->mode = FAILSAFE_QUIET;
            }
            break;
        case SV2:
            if (contact) {
                state = SV1;
                st->mode = NETWORK;
            }
            else if (st->valid && st->temp <= ALARM_OFF_TEMP) { // disable alarm
                state = SV0;
                st->mode = FAILSAFE_QUIET;
            }
            break;
    }
}