#include "config.h"
#include "shared.h"
#include "scheduler.h"
#include "bridge.h"
#include "sense.h"
#include "supervisor.h"
#include "matrix.h"
#include "led.h"

Scheduler sched;
SystemState state = {0, 0, false, 0, {UNKNOWN, 0, false}, FAILSAFE_QUIET};
SenseTask sense(&state);
SupervisorTask supervisor(&state);
MatrixTask matrix(&state);
LedTask led(&state);

void setup() {
    bridgeInit(&state);
    sched.init(SYSTEM_PERIOD);
    sense.init(SENSE_PERIOD);
    sched.addTask(&sense);
    supervisor.init(SUPERVISOR_PERIOD);
    sched.addTask(&supervisor);
    matrix.init(MATRIX_PERIOD);
    sched.addTask(&matrix);
    led.init(LED_PERIOD);
    sched.addTask(&led);
}

void loop() {
    sched.schedule();
}