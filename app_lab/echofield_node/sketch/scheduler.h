#ifndef __SCHEDULER__
#define __SCHEDULER__

#include "task.h"
#include "timer.h"

#define MAX_TASKS 4

class Scheduler {
    int basePeriod;
    int nTasks;
    Task* taskList[MAX_TASKS];
    Timer timer;

    public:
        void init(int basePeriod);
        bool addTask(Task* task);
        void schedule();
};

#endif