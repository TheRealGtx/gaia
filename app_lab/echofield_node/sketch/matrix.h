#ifndef __MATRIX__
#define __MATRIX__

#include <Arduino_LED_Matrix.h>
#include "shared.h"
#include "task.h"

class MatrixTask: public Task {
    SystemState* st;
    enum { MX0, MX1, MX2 } state;   // MX0 not in the network, MX1 in network, MX2 local alarm
    int tickCount;  // animation tick
    bool allOn;
    uint8_t frame[ROWS * COLS];
    Arduino_LED_Matrix matrix;

    public:
        MatrixTask(SystemState* st) {
            this->st = st;
        }
        void init(int period);
        void tick();
        void drawX();
        void drawNet(NetState net);
        void toggleAll();

    private:
        void clear();
        void dot(int r, int c);
        void fill(bool on);
        void arrow(int x, int dir);
};

#endif