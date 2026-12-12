/* C | Orbitals.exe | SwitchRecomp Win64 | UE5, minor version unverified
   SwitchRecomp by MZ Labs. See LICENSE.txt and NOTICE.txt.
   IPv4 address conversion, socket constants and poll semantics adapted from
   mkw-recomp runtime/sdk/ov/ov_socket.c (Adrià, MIT, docs/LICENSE-mkw-recomp.txt). */
#include <winsock2.h>
#include <ws2tcpip.h>
#include "rt.h"
#include "native_lan.h"
#include "lan_link.h"

enum { FIRST_FD=3, COUNT=64, QUEUE=64, RESOLVERS=32 };
typedef struct { u16 source, size; u8 bytes[LAN_MAX_DATA]; } Packet;
typedef struct {
    int used, flags, head, count, broadcast, bound, receive_size, send_size;
    u16 port, destination;
    int event, semaphore;
    u64 counter;
    Packet *queue;
} Endpoint;
static Endpoint sockets[COUNT];
static SRWLOCK gate=SRWLOCK_INIT;
static u32 local_ip, peer_ip, resolver_slots;
static u64 resolver_base;
static int active, connected;
static unsigned sent_count, received_count;
static int trace_calls;
static __thread int last_error;

typedef enum {
    OK, AVAILABLE, ADDRESS, OPEN_SOCKET, BIND_SOCKET, CONNECT_SOCKET, CLOSE_SOCKET,
    SEND, SEND_TO, RECEIVE, RECEIVE_FROM, SOCK_NAME, PEER_NAME, GET_OPTION, SET_OPTION,
    CONTROL, IO_CONTROL, SELECT_FDS, POLL_FDS, LOOKUP, FREE_INFO, ERROR_CODE, TRANSLATE,
    NEW_EVENT, READ_EVENT, WRITE_EVENT, READ_FD, WRITE_FD
} Operation;
typedef struct { const char *symbol; Operation op; u64 pc; } Binding;
#define SOCK(name,op) {"_ZN2nn6socket" name,op,0}
static Binding bindings[]={
    {"_ZN2nn4nifm18IsNetworkAvailableEv",AVAILABLE,0},
    {"_ZN2nn4nifm27SubmitNetworkRequestAndWaitEv",OK,0},
    {"_ZN2nn4nifm26GetCurrentPrimaryIpAddressEPNS_6socket6InAddrE",ADDRESS,0},
    {"_nnmusl_socket_TranslateNnmuslFileDescriptorOrPassThrough",TRANSLATE,0},
    SOCK("10InitializeEPvmmi",OK),
    SOCK("13IsInitializedEv",AVAILABLE),
    SOCK("6SocketEiii",OPEN_SOCKET),
    SOCK("5CloseEi",CLOSE_SOCKET),
    SOCK("8ShutdownEii",OK),
    SOCK("4BindEiPK8sockaddrj",BIND_SOCKET),
    SOCK("7ConnectEiPK8sockaddrj",CONNECT_SOCKET),
    SOCK("6SendToEiPKvmiPK8sockaddrj",SEND_TO),
    SOCK("4SendEiPKvmi",SEND),
    SOCK("8RecvFromEiPvmiP8sockaddrPj",RECEIVE_FROM),
    SOCK("4RecvEiPvmi",RECEIVE),
    SOCK("11GetSockNameEiP8sockaddrPj",SOCK_NAME),
    SOCK("11GetPeerNameEiP8sockaddrPj",PEER_NAME),
    SOCK("5FcntlEiiz",CONTROL),
    SOCK("5IoctlEijPvm",IO_CONTROL),
    SOCK("10SetSockOptEiiiPKvj",SET_OPTION),
    SOCK("10GetSockOptEiiiPvPj",GET_OPTION),
    SOCK("6SelectEiP6fd_setS2_S2_P7timeval",SELECT_FDS),
    SOCK("4PollEP6pollfdmi",POLL_FDS),
    SOCK("4PollEPNS0_6PollFdEmi",POLL_FDS),
    SOCK("6SelectEiPNS0_5FdSetES2_S2_PNS0_7TimeValE",SELECT_FDS),
    SOCK("7EventFdEmNS0_12EventFdFlagsE",NEW_EVENT),
    SOCK("11EventFdReadEiPm",READ_EVENT),
    SOCK("12EventFdWriteEim",WRITE_EVENT),
    SOCK("4ReadEiPvm",READ_FD),
    SOCK("5WriteEiPKvm",WRITE_FD),
    SOCK("6SocketENS0_6FamilyENS0_4TypeENS0_8ProtocolE",OPEN_SOCKET),
    SOCK("10SetSockOptEiNS0_5LevelENS0_6OptionEPKvj",SET_OPTION),
    SOCK("7ConnectEiPKNS0_8SockAddrEj",CONNECT_SOCKET),
    SOCK("4SendEiPKvmNS0_7MsgFlagE",SEND),
    SOCK("10GetSockOptEiNS0_5LevelENS0_6OptionEPvPj",GET_OPTION),
    SOCK("4RecvEiPvmNS0_7MsgFlagE",RECEIVE),
    SOCK("5FcntlEiNS0_12FcntlCommandEz",CONTROL),
    SOCK("11GetAddrInfoEPKcS2_PKNS0_8AddrInfoEPPS3_",LOOKUP),
    SOCK("12FreeAddrInfoEPNS0_8AddrInfoE",FREE_INFO),
    SOCK("11GetAddrInfoEPKcS2_PK8addrinfoPPS3_",LOOKUP),
    SOCK("12FreeAddrInfoEP8addrinfo",FREE_INFO),
    SOCK("12GetLastErrorEv",ERROR_CODE),
    SOCK("12GetLastErrnoEv",ERROR_CODE)
};
#undef SOCK
#define BINDINGS (sizeof bindings/sizeof *bindings)

static int fail_with(int error) {
    last_error=error;
    return -1;
}

static void release_endpoint(Endpoint *s) {
    free(s->queue);
    memset(s,0,sizeof *s);
}

static Endpoint *by_port(u16 port) {
    for (int i=FIRST_FD;i<COUNT;i++)
        if (sockets[i].used && sockets[i].port==port) return sockets+i;
    return NULL;
}

static void enqueue(u16 src, u16 dst, const u8 *data, int n) {
    Endpoint *s=by_port(dst);
    if (!s || (s->destination && s->destination!=src) || s->count==QUEUE) return;
    Packet *p=&s->queue[(s->head+s->count++)%QUEUE];
    p->source=src;
    p->size=(u16)n;
    memcpy(p->bytes,data,n);
    if (++received_count==1 || !(received_count%1000))
        LOG("LAN: received %u guest datagrams, latest %u -> %u\n",received_count,src,dst);
}

static void pump(void) {
    int now=lan_poll(enqueue);
    if (connected && !now) {
        for (int i=FIRST_FD;i<COUNT;i++) sockets[i].count=0;
    }
    connected=now;
}

static int address_in(u64 a, u32 len, u32 *ip, u16 *port) {
    if (len<8 || !guest_span_readable(a,8,1) || GP(a)[1]!=2) return 0;
    u16 value;
    memcpy(&value,GP(a)+2,2);
    *port=ntohs(value);
    *ip=gr32(a+4);
    return 1;
}

static void write_address(u64 a, u32 size, u32 ip, u16 port) {
    u8 b[16]={16,2};
    port=htons(port);
    memcpy(b+2,&port,2);
    memcpy(b+4,&ip,4);
    memcpy(GP(a),b,size<16?size:16);
}

static int address_out(u64 a, u64 len, u32 ip, u16 port) {
    if (!guest_span_writable(len,4,1) || !guest_span_readable(len,4,1)) return fail_with(14);
    u32 size=gr32(len);
    if (!guest_span_writable(a,size<16?size:16,1)) return fail_with(14);
    write_address(a,size,ip,port);
    gw32(len,16);
    return 0;
}

static int read_text(u64 a, char *dst, int size) {
    for (int i=0;i<size;i++) {
        if (!guest_span_readable(a+i,1,1)) return 0;
        if (!(dst[i]=*GP(a+i))) return 1;
    }
    return 0;
}

/* Numeric service and literal local/peer IPv4 only. No host DNS queries.
   The guest uses a 48-byte addrinfo followed here by a 16-byte sockaddr. */
static int lookup(u64 *x) {
    char text[16];
    u32 ip=local_ip;
    unsigned long port=0;
    if (!guest_span_writable(x[3],8,1)) return 4;
    gw64(x[3],0);
    if (x[0] && (!read_text(x[0],text,sizeof text) || InetPtonA(AF_INET,text,&ip)!=1 ||
                 (ip && ip!=local_ip && ip!=peer_ip))) return 8;
    if (x[1]) {
        char *end;
        if (!read_text(x[1],text,sizeof text)) return 8;
        port=strtoul(text,&end,10);
        if (port>65535 || *end) return 8;
    }
    if (x[2]) {
        if (!guest_span_readable(x[2],16,1)) return 4;
        u32 family=gr32(x[2]+4), type=gr32(x[2]+8), protocol=gr32(x[2]+12);
        if ((family && family!=2) || (type && type!=2) || (protocol && protocol!=17)) return 8;
    }
    for (int i=0;i<RESOLVERS;i++) if (!(resolver_slots&(1u<<i))) {
        u64 a=resolver_base+64*i;
        if (!guest_span_writable(a,64,1)) return 6;
        resolver_slots|=1u<<i;
        memset(GP(a),0,64);
        gw32(a+4,2);
        gw32(a+8,2);
        gw32(a+12,17);
        gw32(a+16,16);
        gw64(a+32,a+48);
        write_address(a+48,16,ip,(u16)port);
        gw64(x[3],a);
        return 0;
    }
    return 6;
}

static int socket_option(Endpoint *s, u64 *x, int set) {
    if ((int)x[1]!=0xffff) return fail_with(92);
    int *value=NULL;
    switch ((int)x[2]) {
        case 0x20: value=&s->broadcast; break;
        case 0x1001: value=&s->send_size; break;
        case 0x1002: value=&s->receive_size; break;
        case 0x4: case 0x200: case 0x1007: break; /* reuse hints, SO_ERROR */
        default: return fail_with(92);
    }
    if (set) {
        if ((u32)x[4]<4 || !guest_span_readable(x[3],4,1)) return fail_with(14);
        if (value) *value=(int)gr32(x[3]);
    } else {
        if (!guest_span_readable(x[4],4,1) || gr32(x[4])<4 ||
            !guest_span_writable(x[4],4,1) || !guest_span_writable(x[3],4,1)) return fail_with(14);
        gw32(x[3],value?(u32)*value:0);
        gw32(x[4],4);
    }
    return 0;
}

/* The engine uses read/write/exception bitsets and a pair of 64-bit time values.
   Never block a guest core indefinitely. The UE receive loop retries timed waits. */
static int readiness(u64 *x, int poll_mode) {
    u64 timeout=10, start=GetTickCount64(), masks[3]={0};
    int count=(int)(poll_mode?x[1]:x[0]);
    if (count<0 || count>COUNT || (poll_mode && x[1]>COUNT)) return fail_with(22);
    if (poll_mode) {
        if ((int)x[2]>=0 && (int)x[2]<10) timeout=(int)x[2];
    } else {
        if (x[4]) {
            if (!guest_span_readable(x[4],16,1)) return fail_with(14);
            u64 us=gr64(x[4]+8);
            if (!gr64(x[4]) && us<10000) timeout=(us+999)/1000;
        }
        for (int k=0;k<3;k++) if (x[k+1]) {
            if (!guest_span_readable(x[k+1],8,1)) return fail_with(14);
            masks[k]=gr64(x[k+1]);
        }
    }
    for (;;) {
        int n=0;
        u64 output[3]={0};
        if (poll_mode && count && (!guest_span_readable(x[0],count*8,1) ||
                                  !guest_span_writable(x[0],count*8,1))) return fail_with(14);
        for (int i=0;i<count;i++) {
            u64 a=x[0]+8*i;
            int fd=poll_mode?(int)gr32(a):i;
            u64 bit=1ull<<i;
            int requested=poll_mode?(int)(gr32(a+4)&0xffff):
                ((masks[0]&bit?1:0)|(masks[1]&bit?4:0)|(masks[2]&bit?8:0));
            int result=0;
            if (fd>=0 && (poll_mode || requested)) {
                if (fd>=COUNT || !sockets[fd].used) {
                    if (!poll_mode) return fail_with(9);
                    result=32;
                } else {
                    Endpoint *s=sockets+fd;
                    result=requested&((s->count || s->counter?1:0) |
                                      (s->counter<UINT64_MAX-1?4:0));
                }
            }
            if (poll_mode) {
                gw32(a+4,(u32)requested|((u32)result<<16));
                n+=!!result;
            } else {
                if (result&1) { output[0]|=bit; n++; }
                if (result&4) { output[1]|=bit; n++; }
            }
        }
        if (n || GetTickCount64()-start>=timeout) {
            if (!poll_mode) {
                for (int k=0;k<3;k++)
                    if (x[k+1] && !guest_span_writable(x[k+1],8,1)) return fail_with(14);
                for (int k=0;k<3;k++) if (x[k+1]) gw64(x[k+1],output[k]);
            }
            return n;
        }
        ReleaseSRWLockExclusive(&gate);
        Sleep(1);
        AcquireSRWLockExclusive(&gate);
        if (!active) return fail_with(4);
        pump();
    }
}

static int bind_port(Endpoint *s, u16 port) {
    if (s->bound) return fail_with(22);
    if (!port) {
        for (unsigned i=49152;i<65536;i++) if (!by_port((u16)i)) { port=(u16)i; break; }
    }
    if (!port || by_port(port)) return fail_with(98);
    s->port=port;
    s->bound=1;
    LOG("LAN: guest bound UDP %u\n",port);
    return 0;
}

static int socket_call(Operation op, u64 *x) {
    int fd=(int)x[0];
    u32 ip;
    u16 port;
    switch (op) {
        case OK: return 0;
        case AVAILABLE: return 1;
        case ADDRESS:
            if (!guest_span_writable(x[0],4,1)) return fail_with(14);
            gw32(x[0],local_ip);
            return 0;
        case TRANSLATE: return fd;
        case NEW_EVENT:
            if (x[0]==UINT64_MAX) return fail_with(22);
            for (int i=FIRST_FD;i<COUNT;i++) if (!sockets[i].used) {
                sockets[i]=(Endpoint){.used=1,.event=1,.counter=x[0],
                    .semaphore=(int)(x[1]&1),.flags=(x[1]&4)?0x800:0};
                return i;
            }
            return fail_with(24);
        case ERROR_CODE: return last_error;
        case SELECT_FDS: case POLL_FDS: return readiness(x,op==POLL_FDS);
        case LOOKUP: return lookup(x);
        case FREE_INFO:
            if (x[0]>=resolver_base && x[0]-resolver_base<64*RESOLVERS && !(x[0]&63))
                resolver_slots&=~(1u<<((x[0]-resolver_base)/64));
            return 0;
        case OPEN_SOCKET:
            if (fd!=2 || (x[1]&0x0fffffff)!=2 || ((int)x[2] && (int)x[2]!=17))
                return fail_with(97);
            for (int i=FIRST_FD;i<COUNT;i++) if (!sockets[i].used) {
                Packet *q=calloc(QUEUE,sizeof *q);
                if (!q) return fail_with(105);
                sockets[i]=(Endpoint){.used=1,.flags=0x800,.queue=q,
                    .receive_size=QUEUE*LAN_MAX_DATA,.send_size=QUEUE*LAN_MAX_DATA};
                return i;
            }
            return fail_with(24);
        default: break;
    }
    if (fd<FIRST_FD || fd>=COUNT || !sockets[fd].used) return fail_with(9);
    Endpoint *s=sockets+fd;
    if (s->event && op!=CLOSE_SOCKET && op!=CONTROL) {
        /* Wakeups are local counters, never messages to the remote PC. */
        if (op==READ_EVENT || op==READ_FD) {
            if (op==READ_FD && x[2]<8) return fail_with(22);
            if (!s->counter) return fail_with(11);
            if (!guest_span_writable(x[1],8,1)) return fail_with(14);
            u64 value=s->semaphore?1:s->counter;
            s->counter-=value;
            gw64(x[1],value);
            return op==READ_FD?8:0;
        }
        if (op==WRITE_EVENT || op==WRITE_FD) {
            if (op==WRITE_FD && (x[2]<8 || !guest_span_readable(x[1],8,1))) return fail_with(14);
            u64 value=op==WRITE_EVENT?x[1]:gr64(x[1]);
            if (value==UINT64_MAX) return fail_with(22);
            if (value>=UINT64_MAX-s->counter) return fail_with(11);
            s->counter+=value;
            return op==WRITE_FD?8:0;
        }
        return fail_with(88);
    }
    switch (op) {
        case CLOSE_SOCKET: release_endpoint(s); return 0;
        case GET_OPTION: case SET_OPTION: return socket_option(s,x,op==SET_OPTION);
        case CONTROL:
            if ((int)x[1]==3) return s->flags;
            if ((int)x[1]!=4) return fail_with(22);
            s->flags=(int)x[2];
            return 0;
        case IO_CONTROL:
            if ((u32)x[1]!=0x4004667f || x[3]<4) return fail_with(22);
            if (!guest_span_writable(x[2],4,1)) return fail_with(14);
            gw32(x[2],s->count?s->queue[s->head].size:0);
            return 0;
        case BIND_SOCKET:
            if (!address_in(x[1],(u32)x[2],&ip,&port)) return fail_with(22);
            if (ip && ip!=local_ip) return fail_with(99);
            return bind_port(s,port);
        case CONNECT_SOCKET:
            if (!address_in(x[1],(u32)x[2],&ip,&port) || !port || ip!=peer_ip) return fail_with(101);
            if (!s->bound && bind_port(s,0)<0) return -1;
            s->destination=port;
            return 0;
        case SOCK_NAME: return address_out(x[1],x[2],local_ip,s->port);
        case PEER_NAME:
            if (!s->destination) return fail_with(107);
            return address_out(x[1],x[2],peer_ip,s->destination);
        case SEND: case SEND_TO:
            port=s->destination;
            if (op==SEND_TO && x[4]) {
                if (!address_in(x[4],(u32)x[5],&ip,&port)) return fail_with(22);
                /* Fan out UE LAN discovery only inside the pinned tunnel. */
                if (ip!=peer_ip && !(s->broadcast && ip==0xffffffff)) return fail_with(101);
            }
            if (!port) return fail_with(89);
            if (x[2]>LAN_MAX_DATA) return fail_with(90);
            if (x[2] && !guest_span_readable(x[1],x[2],1)) return fail_with(14);
            if (!s->bound && bind_port(s,0)<0) return -1;
            if (!connected || !lan_send(s->port,port,x[2]?GP(x[1]):NULL,(int)x[2])) return fail_with(11);
            if (++sent_count==1 || !(sent_count%1000))
                LOG("LAN: sent %u guest datagrams, latest %u -> %u\n",sent_count,s->port,port);
            return (int)x[2];
        case RECEIVE: case RECEIVE_FROM: {
            if (!s->count) return fail_with(11);
            Packet *p=s->queue+s->head;
            int n=x[2]<p->size?(int)x[2]:p->size;
            if (n && !guest_span_writable(x[1],n,1)) return fail_with(14);
            if (op==RECEIVE_FROM && x[4] && address_out(x[4],x[5],peer_ip,p->source)<0) return -1;
            if (n) memcpy(GP(x[1]),p->bytes,n);
            if (!(x[3]&2)) { s->head=(s->head+1)%QUEUE; s->count--; }
            return n;
        }
        default: return fail_with(38);
    }
}

static void sdk_call(CPU *c, u64 pc) {
    static unsigned traces[BINDINGS];
    int result=-1;
    AcquireSRWLockExclusive(&gate);
    if (active) {
        for (size_t i=0;i<BINDINGS;i++) if (pc==bindings[i].pc) {
            pump();
            result=socket_call(bindings[i].op,c->x);
            if (trace_calls && traces[i]<4) {
                traces[i]++;
                LOG("LAN trace: %s -> %d (error %d)\n",bindings[i].symbol,result,
                    result<0?last_error:0);
                if (bindings[i].op==SEND_TO && c->x[4]) {
                    u32 ip;
                    u16 port;
                    if (address_in(c->x[4],(u32)c->x[5],&ip,&port))
                        LOG("LAN trace: send destination %s port %u bytes %llu\n",
                            ip==peer_ip?"peer":ip==local_ip?"local":"other",port,
                            (unsigned long long)c->x[2]);
                }
            }
            break;
        }
    }
    ReleaseSRWLockExclusive(&gate);
    c->x[0]=(u64)(i64)result;
    c->pc=c->x[30];
}

extern u64 hle_symbol(const char *name);
int native_lan_install(void) {
    const char *role=getenv("SWR_LAN_ROLE");
    if (!role || !*role || !strcmp(role,"off")) return 1;
    if (active || getenv("SWR_NO_HLE") || (strcmp(role,"host") && strcmp(role,"join"))) return 0;
    const SwrModInfo *sdk=NULL;
    for (u32 i=0;i<g_mod->nmods;i++) {
        const SwrModInfo *mod=g_mod->mods+i;
        if (!strcmp(mod->name,"sdk")) sdk=mod;
    }
    if (!sdk) return 0;
    /* Resolve all guest virtual addresses before changing any dispatch entries. */
    for (size_t i=0;i<BINDINGS;i++) {
        u64 pc=hle_symbol(bindings[i].symbol);
        if (!pc || (pc&3) || pc<g_code_lo || pc>=g_code_hi ||
            pc-(sdk->base+sdk->text_off)>=sdk->text_size) {
            WARN("LAN: missing or out-of-range SDK function %s\n",bindings[i].symbol);
            return 0;
        }
        for (size_t j=0;j<i;j++) if (bindings[j].pc==pc) return 0;
        bindings[i].pc=pc;
    }
    if (!lan_open(!strcmp(role,"host"),&local_ip,&peer_ip)) return 0;
    trace_calls=getenv("SWR_LAN_TRACE")!=NULL;
    resolver_base=kmem_alloc(4096,MS_TLS,PERM_RW);
    if (!resolver_base) { lan_close(); return 0; }
    for (size_t i=0;i<BINDINGS;i++)
        g_disp[(bindings[i].pc-g_code_lo)/4]=sdk_call;
    active=1;
    LOG("LAN: installed %u SDK bindings\n",(unsigned)BINDINGS);
    return 1;
}

void native_lan_tick(void) {
    if (!active) return;
    AcquireSRWLockExclusive(&gate);
    pump();
    ReleaseSRWLockExclusive(&gate);
}

void native_lan_stop(void) {
    if (!active) return;
    AcquireSRWLockExclusive(&gate);
    active=connected=0;
    lan_close();
    for (int i=FIRST_FD;i<COUNT;i++) release_endpoint(sockets+i);
    LOG("LAN: stopped, guest datagrams sent %u received %u\n",sent_count,received_count);
    ReleaseSRWLockExclusive(&gate);
}

/* Diagnostic only. Use the same loaded SDK dispatch slots and guest memory as UE.
   Neither the game thread nor the renderer runs in this mode. */
static int check_call(Operation op, u64 a, u64 b, u64 d, u64 e, u64 f, u64 g) {
    CPU c={0};
    u64 args[]={a,b,d,e,f,g};
    memcpy(c.x,args,sizeof args);
    for (size_t i=0;i<BINDINGS;i++) if (bindings[i].op==op) {
        u64 pc=bindings[i].pc;
        c.pc=pc;
        c.x[30]=0x1000;
        g_disp[(pc-g_code_lo)/4](&c,pc);
        return c.pc==0x1000?(int)c.x[0]:-1;
    }
    return -1;
}

int native_lan_check(void) {
    if (!native_lan_install() || !active) return 2;
    int host=!strcmp(getenv("SWR_LAN_ROLE"),"host");
    int result=3, fd=check_call(OPEN_SOCKET,2,2,17,0,0,0);
    u64 a=kmem_alloc(4096,MS_TLS,PERM_RW);
    if (fd<0 || !a) goto done;
    write_address(a,16,local_ip,7777);
    if (check_call(BIND_SOCKET,fd,a,16,0,0,0)) goto done;
    write_address(a,16,peer_ip,7777);
    u32 challenge=host?0x48545354:0x4a545354;
    u32 answer=host?0x4a545354:0x48545354;
    u64 start=GetTickCount64(), next=0, success=0;
    int seen=0;
    while (GetTickCount64()-start<30000) {
        u64 now=GetTickCount64();
        if (now>=next) {
            gw32(a+16,challenge);
            gw32(a+20,seen?answer:0);
            check_call(SEND_TO,fd,a+16,8,0,a,16);
            next=now+100;
        }
        gw32(a+64,16);
        if (check_call(RECEIVE_FROM,fd,a+32,8,0,a+48,a+64)==8 &&
            gr32(a+52)==peer_ip && gr32(a+32)==answer) {
            seen=1;
            if (gr32(a+36)==challenge && !success) success=now;
        }
        if (success && now-success>=800) { result=0; break; }
        Sleep(10);
    }
done:
    LOG("LAN: SDK datagram check %s (no game session)\n",result?"failed":"passed");
    native_lan_stop();
    return result;
}
