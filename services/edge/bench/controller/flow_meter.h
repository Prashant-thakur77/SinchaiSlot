#pragma once
// On the bench the flow sensor hangs on board B. Its count is read over the cable, from the same register in which the simulated
// drive keeps its water meter, so the emulator's branch of the original file is the right one here.
#include "drive.h"

#ifdef SINCHAI_SERIAL_UPLINK
#include "../../firmware/include/flow_meter.h"
#else
#define SINCHAI_SERIAL_UPLINK
#include "../../firmware/include/flow_meter.h"
#undef SINCHAI_SERIAL_UPLINK
#endif
