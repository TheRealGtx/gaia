#ifndef __SUPERVISOR__
#define __SUPERVISOR__

#include "shared.h"
#include "task.h"

class SupervisorTask: public Task {
    SystemState* st;
    enum { SV0, SV1, SV2 } state;

    public:
        SupervisorTask(SystemState* st) {
            this->st = st;
        }
        void init(int period);
        void tick();
};

#endif