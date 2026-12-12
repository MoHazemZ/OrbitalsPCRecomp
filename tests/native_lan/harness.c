/* C | Orbitals.exe SDK test process | Win64 | UE5, minor version unverified
   Compiles the actual link and SDK callbacks with a bounded guest memory fixture. */
#include <assert.h>
#include "lan_link.c"
#include "native_lan.c"

static u8 ram[0x10000];
u8 *g_mem=ram;
static GuestFn entries[256];
GuestFn *g_disp=entries;
u64 g_code_lo=0x1000,g_code_hi=0x1400;
static SwrModInfo sdk={.name="sdk",.base=0x1000,.text_size=0x400};
static SwrModule module={.nmods=1,.mods=&sdk};
const SwrModule *g_mod=&module;
static int missing;

void logf_(int level,const char *fmt,...) {
    (void)level;
    va_list ap;
    va_start(ap,fmt);
    vfprintf(stderr,fmt,ap);
    va_end(ap);
}
int guest_span_readable(u64 a,u64 n,u64 align) {
    return a>=0x100 && a<sizeof ram && n<=sizeof ram-a && !(a%align);
}
int guest_span_writable(u64 a,u64 n,u64 align) { return guest_span_readable(a,n,align); }
u64 kmem_alloc(u64 size,u32 state,u32 perm) {
    static u64 next=0x8000;
    (void)state;
    (void)perm;
    next+=size;
    return next-size;
}
u64 hle_symbol(const char *name) {
    for (size_t i=0;i<BINDINGS;i++) if (!strcmp(name,bindings[i].symbol))
        return missing && i==BINDINGS-1?0x1400:g_code_lo+i*4;
    return 0;
}

static void test_wire(void) {
    u8 b[HEADER+3+MAC]={'O','R','B',2,CONFIRM,2};
    LanLink *l=&link_state;
    u64 peer=l->local^1, seq=1;
    memcpy(b+8,&peer,8);
    memcpy(b+24,&seq,8);
    assert(sign_message(l,b,HEADER,b+HEADER));
    accept_packet(l,b,HEADER+MAC,1,enqueue);
    assert(!l->ready); /* right key, wrong challenge */
    memcpy(b+16,&l->local,8);
    assert(sign_message(l,b,HEADER,b+HEADER));
    accept_packet(l,b,HEADER+MAC,2,enqueue);
    assert(l->ready);
    u16 port=7777;
    memcpy(b+32,&port,2);
    memcpy(b+34,&port,2);
    b[4]=DATA;
    b[6]=3;
    b[24]=4;
    memcpy(b+HEADER,"abc",3);
    assert(sign_message(l,b,HEADER+3,b+HEADER+3));
    b[HEADER]^=1;
    accept_packet(l,b,sizeof b,3,enqueue);
    assert(!by_port(port)->count);
    b[HEADER]^=1;
    accept_packet(l,b,sizeof b-1,4,enqueue);
    assert(!by_port(port)->count);
    accept_packet(l,b,sizeof b,5,enqueue);
    accept_packet(l,b,sizeof b,6,enqueue);
    assert(by_port(port)->count==1);
    b[24]=3;
    assert(sign_message(l,b,HEADER+3,b+HEADER+3));
    accept_packet(l,b,sizeof b,7,enqueue);
    assert(by_port(port)->count==2); /* out of order but not a duplicate */
    assert(new_sequence(l,100) && !new_sequence(l,35));
    l->last_rx=GetTickCount64();
    connected=1;
}

static void test_sdk(void) {
    assert(native_lan_install() && active);
    int wake=check_call(NEW_EVENT,0,4,0,0,0,0);
    assert(wake>=FIRST_FD);
    assert(check_call(READ_EVENT,wake,256,0,0,0,0)==-1 && last_error==11);
    assert(!check_call(WRITE_EVENT,wake,5,0,0,0,0));
    gw64(512,1ull<<wake);
    assert(check_call(SELECT_FDS,wake+1,512,0,0,1024,0)==1 && gr64(512)==(1ull<<wake));
    assert(!check_call(READ_EVENT,wake,256,0,0,0,0) && gr64(256)==5);
    assert(!check_call(CLOSE_SOCKET,wake,0,0,0,0,0));
    wake=check_call(NEW_EVENT,2,5,0,0,0,0);
    assert(check_call(READ_FD,wake,256,8,0,0,0)==8 && gr64(256)==1);
    assert(check_call(WRITE_FD,wake,256,8,0,0,0)==8 && sockets[wake].counter==2);
    assert(!check_call(CLOSE_SOCKET,wake,0,0,0,0,0));
    assert(check_call(ADDRESS,256,0,0,0,0,0)==0 && gr32(256)==local_ip);
    assert(check_call(OPEN_SOCKET,2,1,6,0,0,0)==-1);
    int fd=check_call(OPEN_SOCKET,2,2,17,0,0,0);
    assert(fd>=FIRST_FD);
    write_address(512,16,local_ip,7777);
    assert(!check_call(BIND_SOCKET,fd,512,16,0,0,0));
    assert(check_call(BIND_SOCKET,fd,512,16,0,0,0)==-1);
    assert(check_call(CONTROL,fd,3,0,0,0,0)==0x800);
    assert(!check_call(CONTROL,fd,4,0x800,0,0,0));
    assert(check_call(RECEIVE,fd,768,1,0,0,0)==-1);
    assert(check_call(ERROR_CODE,0,0,0,0,0,0)==11);
    write_address(512,16,htonl(0x08080808),7777);
    assert(check_call(SEND_TO,fd,768,3,0,512,16)==-1 && last_error==101);
    write_address(512,16,peer_ip,7777);
    assert(check_call(SEND_TO,fd,768,LAN_MAX_DATA+1,0,512,16)==-1 && last_error==90);
    assert(check_call(SEND_TO,fd,0xffff,4,0,512,16)==-1 && last_error==14);
    strcpy((char*)GP(768),"127.0.0.2");
    strcpy((char*)GP(800),"7777");
    assert(!check_call(LOOKUP,768,800,0,832,0,0));
    u64 info=gr64(832);
    assert(gr32(info+4)==2 && gr32(info+8)==2 && gr32(info+12)==17 &&
           gr32(info+16)==16 && gr32(gr64(info+32)+4)==peer_ip && !gr64(info+40));
    assert(!check_call(FREE_INFO,info,0,0,0,0,0) && !resolver_slots);
    strcpy((char*)GP(768),"example.com");
    assert(check_call(LOOKUP,768,800,0,832,0,0)==8 && !gr64(832));
    test_wire();
    assert(!check_call(IO_CONTROL,fd,0x4004667f,768,8,0,0) && gr32(768)==3);
    gw64(768,1ull<<fd);
    assert(check_call(SELECT_FDS,fd+1,768,0,0,1024,0)==1 && gr64(768)==(1ull<<fd));
    gw32(768,fd);
    gw32(772,1);
    assert(check_call(POLL_FDS,768,1,0,0,0,0)==1 && gr32(772)==0x10001);
    assert(check_call(RECEIVE,fd,0xffff,3,0,0,0)==-1 && last_error==14);
    gw32(832,16);
    assert(check_call(RECEIVE_FROM,fd,768,32,2,800,832)==3 && !memcmp(GP(768),"abc",3));
    assert(gr32(804)==peer_ip && gr32(832)==16 && sockets[fd].count==2);
    assert(check_call(RECEIVE,fd,768,2,0,0,0)==2 && sockets[fd].count==1);
    link_state.last_rx=GetTickCount64()-11000;
    native_lan_tick();
    assert(!sockets[fd].count && !connected);
    assert(!check_call(CLOSE_SOCKET,fd,0,0,0,0,0));
    assert(check_call(CLOSE_SOCKET,fd,0,0,0,0,0)==-1);
    native_lan_stop();
}

int main(int argc,char **argv) {
    assert(argc==2);
    if (!strcmp(argv[1],"pair")) return native_lan_check();
    if (!strcmp(argv[1],"sdk")) { test_sdk(); return 0; }
    if (!strcmp(argv[1],"wrong")) {
        assert(native_lan_install());
        for (int i=0;i<150;i++) {
            native_lan_tick();
            assert(!connected);
            Sleep(10);
        }
        native_lan_stop();
        return 0;
    }
    missing=!strcmp(argv[1],"missing");
    assert(native_lan_install()==!strcmp(argv[1],"off"));
    assert(!active && link_state.sock==INVALID_SOCKET);
    for (size_t i=0;i<BINDINGS;i++) assert(!entries[i]);
    return 0;
}
