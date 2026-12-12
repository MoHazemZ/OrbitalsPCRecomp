/* C | Orbitals.exe | SwitchRecomp Win64 | UE5, minor version unverified */
#ifndef SWR_NATIVE_LAN_H
#define SWR_NATIVE_LAN_H
#ifdef _WIN32
int native_lan_install(void);
int native_lan_check(void);
void native_lan_tick(void);
void native_lan_stop(void);
#endif
#endif
