/* Single-instance development runtime. One call performs one IEC scan. */
#include "iec_std_lib.h"
#include "accessor.h"
#include "POUS.h"
#include "POUS.c"

static ORDERCYCLE_data__ cycle;

void reset_cycle(void) {
    ORDERCYCLE_init__(&cycle, 0);
}

int step(int response, int fresh, int prior, int current) {
    cycle.RESPONSE.value = response;
    cycle.FRESH.value = fresh;
    cycle.PRIORMASK.value = prior;
    cycle.CURRENTMASK.value = current;
    ORDERCYCLE_body__(&cycle);
    return cycle.COMMAND.value;
}
