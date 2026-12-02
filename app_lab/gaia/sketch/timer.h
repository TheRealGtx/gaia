#ifndef __TIMER__
#define __TIMER__

class Timer {
    int period;
    unsigned long lastTick;

    public:
        void setupPeriod(int period);
        void waitForNextTick();
};

#endif