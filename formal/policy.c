#include "iec_std_lib.h"
#include "accessor.h"
#include "POUS.h"
#include "POUS.c"
#include <string.h>

static POLICY_data__ plc;
void reset(void) {
    memset(&plc, 0, sizeof(plc));
    POLICY_init__(&plc, 0);
}
int scan(int mode, int status, int prior, int mask, int fresh) {
    plc.MODE.value = mode;
    plc.STATUS.value = status;
    plc.BASELINE.value = prior;
    plc.BEAMS.value = mask;
    plc.FRESH.value = fresh;
    POLICY_body__(&plc);
    return plc.COMMAND.value;
}
