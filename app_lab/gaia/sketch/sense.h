#ifndef __SENSE__
#define __SENSE__

#include <Modulino.h>
#include "shared.h"
#include "task.h"

class SenseTask: public Task {
    SystemState* st;
    enum { SN0, SN1 } state;    // SN0 sensor ok, SN1 sensor broken
    int errors;
    ModulinoThermo thermo;

    public:
        SenseTask(SystemState* st) {
            this->st = st;
        }
        void init(int period);
        void tick();
        void read(float temp, float hum);
        void invalidate();
};

#endif