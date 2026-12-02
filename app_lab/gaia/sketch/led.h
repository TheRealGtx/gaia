#ifndef __LED__
#define __LED__

#include "shared.h"
#include "task.h"

class LedTask: public Task {
    SystemState* st;
    enum { L0, L1, L2 } state;
    int current;    // colour on the led now

    public:
        LedTask(SystemState* st) {
            this->st = st;
        }
        void init(int period);
        void tick();
        void set(int colour);
        void write(bool red, bool green, bool blue);
        static int colour(NetState net);
};

#endif