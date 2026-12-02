#ifndef __CONFIG__
#define __CONFIG__

// periods (ms)
#define SYSTEM_PERIOD 50        // GCD of the task periods
#define SENSE_PERIOD 500
#define SUPERVISOR_PERIOD 500
#define MATRIX_PERIOD 150
#define LED_PERIOD 250

// sense
#define MAX_ERRORS 3            // invalid readings in a row before the sensor is considered faulty
#define MIN_TEMP -40.0          // HS3003 range
#define MAX_TEMP 125.0

// supervisor
#define CONTACT_TIMEOUT 5000    // ms without receiving state before the fail safe mode
#define ALARM_ON_TEMP 45.0
#define ALARM_OFF_TEMP 40.0

// network state
#define UNKNOWN 99

// led matrix
#define ROWS 8
#define COLS 13
#define DOT_ON 7                // brightness of a dot

// led colours as (R, G, B)
#define C_OFF 0
#define C_RED 1
#define C_GREEN 2
#define C_AMBER 3               // red + green
#define C_BLUE 4
#define C_WHITE 7

#endif