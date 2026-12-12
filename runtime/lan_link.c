/* C | Orbitals.exe | SwitchRecomp Win64 | UE5, minor version unverified
   LAN v2. Configuration and hex parser adapted from Orbitals_Native_LAN_Experimental.
   LAN address rules adapted from mkw-recomp ov_socket.c, Adrià (MIT, docs/LICENSE-mkw-recomp.txt).
   SwitchRecomp by MZ Labs. See LICENSE.txt and NOTICE.txt. */
#include <winsock2.h>
#include <ws2tcpip.h>
#include <bcrypt.h>
#include "rt.h"
#include "lan_link.h"

enum { HELLO=1, CONFIRM, DATA, BYE, HEADER=36, MAC=32 };
typedef struct {
    SOCKET sock;
    BCRYPT_ALG_HANDLE alg;
    u8 key[16], role;
    u64 local, remote, sent, high, window, last_rx, next_ping;
    int ready;
} LanLink;
static LanLink link_state = {.sock=INVALID_SOCKET};

static int hex_digit(int c) {
    if (c >= '0' && c <= '9') return c-'0';
    if (c >= 'A' && c <= 'F') return c-'A'+10;
    if (c >= 'a' && c <= 'f') return c-'a'+10;
    return -1;
}

static int decode_key(const char *s, u8 *key) {
    if (!s || strlen(s)!=32) return 0;
    unsigned nz=0;
    for (int i=0;i<16;i++) {
        int a=hex_digit(s[i*2]), b=hex_digit(s[i*2+1]);
        if (a<0 || b<0) return 0;
        key[i]=(u8)((a<<4)|b);
        nz|=key[i];
    }
    return nz!=0;
}

static int address_class(u32 h) {
    if ((h>>24)==127) return 1;
    if ((h>>24)==10 || (h>>20)==0xac1 || (h>>16)==0xc0a8) return 2;
    if ((h>>22)==(100u<<2|1)) return 3;
    if ((h>>24)==26) return 4;
    return 0;
}

static int fresh_nonce(LanLink *l) {
    return BCryptGenRandom(NULL,(PUCHAR)&l->local,8,BCRYPT_USE_SYSTEM_PREFERRED_RNG)==0 && l->local;
}

int lan_open(int host, u32 *local, u32 *remote) {
    LanLink *l=&link_state;
    const char *ip=getenv("SWR_LAN_BIND"), *peer=getenv("SWR_LAN_PEER"), *p=getenv("SWR_LAN_PORT");
    if (l->sock!=INVALID_SOCKET) return 0;
    char *end;
    unsigned long port=p ? strtoul(p,&end,10) : 47015;
    struct sockaddr_in from={.sin_family=AF_INET}, to={.sin_family=AF_INET};
    int cls;
    if ((p && *end) || port<1024 || port>65535 || !ip || !peer ||
        InetPtonA(AF_INET,ip,&from.sin_addr)!=1 || InetPtonA(AF_INET,peer,&to.sin_addr)!=1 ||
        from.sin_addr.s_addr==to.sin_addr.s_addr ||
        !(cls=address_class(ntohl(from.sin_addr.s_addr))) ||
        cls!=address_class(ntohl(to.sin_addr.s_addr)) || !decode_key(getenv("SWR_LAN_KEY"),l->key)) {
        WARN("LAN: invalid bind/peer pair, port or session key\n");
        SecureZeroMemory(l->key,sizeof l->key);
        return 0;
    }
    l->role=host?1:2;
    from.sin_port=to.sin_port=htons((u16)port);
    WSADATA ws;
    if (WSAStartup(MAKEWORD(2,2),&ws)) {
        SecureZeroMemory(l->key,sizeof l->key);
        return 0;
    }
    l->sock=socket(AF_INET,SOCK_DGRAM,IPPROTO_UDP);
    u_long nonblock=1;
    int exclusive=1;
    if (l->sock==INVALID_SOCKET ||
        setsockopt(l->sock,SOL_SOCKET,SO_EXCLUSIVEADDRUSE,(const char*)&exclusive,sizeof exclusive) ||
        bind(l->sock,(struct sockaddr*)&from,sizeof from) ||
        connect(l->sock,(struct sockaddr*)&to,sizeof to) ||
        ioctlsocket(l->sock,FIONBIO,&nonblock) ||
        BCryptOpenAlgorithmProvider(&l->alg,BCRYPT_SHA256_ALGORITHM,NULL,BCRYPT_ALG_HANDLE_HMAC_FLAG) ||
        !fresh_nonce(l)) {
        WARN("LAN: UDP bind/connect or crypto initialization failed (Winsock %d)\n",WSAGetLastError());
        if (l->sock==INVALID_SOCKET) WSACleanup();
        lan_close();
        return 0;
    }
    *local=from.sin_addr.s_addr;
    *remote=to.sin_addr.s_addr;
    LOG("LAN: v2 %s on UDP %lu, waiting for authenticated peer\n",host?"host":"join",port);
    return 1;
}

/* Fixed little-endian fields for the Win64 pair, independent of compiler padding.
   The authenticated header carries both session nonces and virtual UDP ports. */
static int sign_message(LanLink *l, u8 *bytes, int n, u8 *out) {
    BCRYPT_HASH_HANDLE hash;
    if (BCryptCreateHash(l->alg,&hash,NULL,0,l->key,sizeof l->key,0)) return 0;
    int ok=!BCryptHashData(hash,bytes,n,0) && !BCryptFinishHash(hash,out,MAC,0);
    BCryptDestroyHash(hash);
    return ok;
}

static int transmit(int type, u16 src, u16 dst, const u8 *data, int n) {
    LanLink *l=&link_state;
    u8 b[HEADER+LAN_MAX_DATA+MAC]={'O','R','B',2,(u8)type,l->role};
    u16 size=(u16)n;
    if (!l->local || n<0 || n>LAN_MAX_DATA || ++l->sent==0) return 0;
    memcpy(b+6,&size,2);
    memcpy(b+8,&l->local,8);
    if (type!=HELLO) memcpy(b+16,&l->remote,8);
    memcpy(b+24,&l->sent,8);
    memcpy(b+32,&src,2);
    memcpy(b+34,&dst,2);
    if (n) memcpy(b+HEADER,data,n);
    if (!sign_message(l,b,HEADER+n,b+HEADER+n)) return 0;
    return send(l->sock,(const char*)b,HEADER+n+MAC,0)==HEADER+n+MAC;
}

int lan_send(u16 src, u16 dst, const u8 *data, int n) {
    return link_state.ready && src && dst && transmit(DATA,src,dst,data,n);
}

static void disconnect_peer(LanLink *l) {
    LOG("LAN: peer disconnected, resetting session\n");
    l->ready=0;
    l->remote=l->sent=l->high=l->window=l->last_rx=l->next_ping=0;
    if (!fresh_nonce(l)) {
        WARN("LAN: cannot refresh nonce, stopping transport\n");
        lan_close();
    }
}

static int new_sequence(LanLink *l, u64 seq) {
    if (!seq) return 0;
    if (seq>l->high) {
        u64 gap=seq-l->high;
        l->window=gap>=64?1:(l->window<<gap)|1;
        l->high=seq;
        return 1;
    }
    u64 back=l->high-seq;
    if (back>=64 || ((l->window>>back)&1)) return 0;
    l->window|=1ull<<back;
    return 1;
}

static void accept_packet(LanLink *l, u8 *b, int len, u64 now, LanReceive receive) {
    u8 tag[MAC];
    u16 n,src,dst;
    u64 sender,echo,seq;
    if (len<HEADER+MAC || len>HEADER+MAC+LAN_MAX_DATA || memcmp(b,"ORB\2",4) ||
        b[5]!=3-l->role || b[4]<HELLO || b[4]>BYE) return;
    memcpy(&n,b+6,2);
    if (len!=HEADER+n+MAC || (b[4]!=DATA && n) ||
        !sign_message(l,b,HEADER+n,tag)) return;
    volatile unsigned diff=0;
    for (int i=0;i<MAC;i++) diff|=tag[i]^b[HEADER+n+i];
    if (diff) return;
    memcpy(&sender,b+8,8);
    memcpy(&echo,b+16,8);
    memcpy(&seq,b+24,8);
    memcpy(&src,b+32,2);
    memcpy(&dst,b+34,2);
    if (!sender || sender==l->local || (l->ready && sender!=l->remote)) return;
    if (b[4]==HELLO) {
        if (!echo) {
            l->remote=sender;
            transmit(CONFIRM,0,0,NULL,0);
        }
        return; /* A replayed hello cannot prolong a connection. */
    }
    if (echo!=l->local || (!l->ready && b[4]!=CONFIRM) || !new_sequence(l,seq)) return;
    if (!l->ready) {
        l->remote=sender;
        l->ready=1;
        transmit(CONFIRM,0,0,NULL,0);
        LOG("LAN: peer authenticated (gameplay connection pending)\n");
    }
    l->last_rx=now;
    if (b[4]==BYE) disconnect_peer(l);
    else if (b[4]==DATA && src && dst) receive(src,dst,b+HEADER,n);
}

int lan_poll(LanReceive receive) {
    LanLink *l=&link_state;
    u64 now=GetTickCount64();
    if (l->sock==INVALID_SOCKET) return 0;
    if (l->ready && now-l->last_rx>10000) disconnect_peer(l);
    if (l->sock==INVALID_SOCKET) return 0;
    if (now>=l->next_ping) {
        transmit(l->ready?CONFIRM:HELLO,0,0,NULL,0);
        l->next_ping=now+(l->ready?1000:300);
    }
    for (int i=0;i<64 && l->sock!=INVALID_SOCKET;i++) {
        u8 b[HEADER+LAN_MAX_DATA+MAC];
        int n=recv(l->sock,(char*)b,sizeof b,0);
        if (n==SOCKET_ERROR) break;
        accept_packet(l,b,n,now,receive);
    }
    return l->ready;
}

void lan_close(void) {
    LanLink *l=&link_state;
    if (l->ready) transmit(BYE,0,0,NULL,0);
    if (l->alg) BCryptCloseAlgorithmProvider(l->alg,0);
    if (l->sock!=INVALID_SOCKET) {
        closesocket(l->sock);
        WSACleanup();
    }
    SecureZeroMemory(l,sizeof *l);
    l->sock=INVALID_SOCKET;
}
