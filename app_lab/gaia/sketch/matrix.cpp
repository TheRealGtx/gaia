#include <Arduino.h>
#include "matrix.h"
#include "config.h"

void MatrixTask::init(int period) {
    Task::init(period);
    matrix.begin();
    matrix.setGrayscaleBits(3);     // brightness
    state = MX0;
    tickCount = 0;
    allOn = false;
    this->drawX();
}

void MatrixTask::clear() {
    for (int i = 0; i < ROWS * COLS; i++) {
        frame[i] = 0;
    }
}

void MatrixTask::dot(int r, int c) {
    if (r >= 0 && r < ROWS && c >= 0 && c < COLS) {
        frame[(r * COLS) + c] = DOT_ON;
    }
}

void MatrixTask::fill(bool on) {
    for (int i = 0; i < ROWS * COLS; i++) {
        frame[i] = on ? DOT_ON : 0;
    }
}

// draws an arrow (both directions) with width of 2 docs and the point on the column x
void MatrixTask::arrow(int x, int dir) {
    for (int r = 0; r < ROWS; r++) {
        int k = (r < 4) ? r : 7 - r;
        int c = (dir > 0) ? x - 3 + k : x + 3 - k;
        this->dot(r, c);
        this->dot(r, c - dir);
    }
}

void MatrixTask::drawX() {
    this->clear();
    for (int r = 0; r < ROWS; r++) {
        this->dot(r, 2 + r);
        this->dot(r, 10 - r);
    }
    matrix.draw(frame);
}

void MatrixTask::drawNet(NetState net) {
    int dist = net.alert ? 0 : net.dist;
    this->clear();

    if (net.dir != 0) {                         // arrow towards the way out
        int shift = tickCount % 6;

        for (int x = -6; x < COLS + 6; x += 6) {
            this->arrow(net.dir > 0 ? x + shift : x - shift, net.dir);
        }

        if (dist == 0 && tickCount % 4 < 2) {   // the node is the hazard, the border flashes
            for (int c = 0; c < COLS; c++) {
                this->dot(0, c);
                this->dot(ROWS - 1, c);
            }
        }
    }
    else if (dist == 0) {   // the node is the hazard and there is no safe neighbour
        this->fill(tickCount % 2);
    }
    else {  // no hazard
        this->dot(3, 6);
        this->dot(4, 6);
    }

    matrix.draw(frame);
}

void MatrixTask::toggleAll() {
    allOn = !allOn;
    this->fill(allOn);
    matrix.draw(frame);
}

void MatrixTask::tick() {
    switch (state) {
        case MX0:
            if (st->mode == NETWORK) {
                state = MX1;
                tickCount = 0;
            }
            else if (st->mode == FAILSAFE_ALARM) {
                state = MX2;
            }
            else {
                this->drawX();
            }
            break;
        case MX1:
            if (st->mode != NETWORK) {
                state = MX0;
            }
            else {
                this->drawNet(netSnapshot(st));
                tickCount++;
            }
            break;
        case MX2:
            if (st->mode == FAILSAFE_QUIET) {
                state = MX0;
            }
            else if (st->mode == NETWORK) {
                state = MX1;
                tickCount = 0;
            }
            else {
                this->toggleAll();
            }
            break;
    }
}