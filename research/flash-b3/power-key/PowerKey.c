#include "os3k.h"

APPLET_HEADER_BEGIN
    APPLET_ID(0xFF04)
    APPLET_NAME("Power key diagnostic")
    APPLET_VERSION(0, 1, "a")
    APPLET_LANGUAGE_EN_US
APPLET_HEADER_END

extern const uint8_t PowerWorker[], PowerWorkerEnd[];

static void DrawReady(void) {
    ClearScreen();
    SetCursorMode(CURSOR_MODE_HIDE);
    PutString("Power key test: no flash writes\n");
    PutString("Enter: RAM loop, IRQs masked\n");
    PutString("First run: do not press On/Off\n");
    PutString("Then repeat and try On/Off.");
}

static void RunProbe(void) {
    uint16_t worker[32] __attribute__((aligned(2)));
    uint32_t length = (uintptr_t)PowerWorkerEnd - (uintptr_t)PowerWorker;
    bool autoOff = IsAutoPowerOffEnabled();
    bool idleSleep = IsIdleSleepEnabled();
    int32_t result;
    if(length > sizeof(worker)) return;
    memcpy(worker, PowerWorker, length);
    ClearScreen();
    PutString("BUSY: running entirely in RAM\n");
    PutString("IRQs masked; no flash writes\n");
    PutString("Returns in about 10-20 seconds\n");
    PutString("Try On/Off during this screen.");
    SetAutoPowerOffEnabled(false);
    SetIdleSleepEnabled(false);
    result = ((int32_t (*)(void))(uintptr_t)worker)();
    SetIdleSleepEnabled(idleSleep);
    SetAutoPowerOffEnabled(autoOff);
    ClearScreen();
    if(result == 0) {
        PutString("RETURNED from RAM loop\n");
        PutString("Enter: repeat the test\n");
        PutString("Watch for delayed shutdown.\n");
        PutString("Applets: leave diagnostic");
    } else {
        PutString("NOT RUN: watchdog is enabled\n");
        PutString("Its configuration was unchanged.\n");
        PutString("Applets: leave diagnostic");
    }
}

void ProcessMessage(Message_e message, uint32_t param, uint32_t* status) {
    *status = 0;
    if(message == MSG_SETFOCUS) DrawReady();
    else if(message == MSG_KEY && param == KEY_ENTER) RunProbe();
}
