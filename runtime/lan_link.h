/* C | Orbitals.exe | SwitchRecomp Win64 | UE5, minor version unverified */
#ifndef SWR_LAN_LINK_H
#define SWR_LAN_LINK_H
#include <stdint.h>
enum { LAN_MAX_DATA = 4096 };
typedef void (*LanReceive)(uint16_t source, uint16_t destination,
                           const uint8_t *payload, int size);
/* All calls are serialized by native_lan.c. Addresses are network order. */
int lan_open(int host, uint32_t *local, uint32_t *remote);
void lan_close(void);
int lan_poll(LanReceive receive);
int lan_send(uint16_t source, uint16_t destination, const uint8_t *data, int size);
#endif
