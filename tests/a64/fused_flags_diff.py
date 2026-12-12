# SwitchRecomp - Copyright 2026 MZ Labs
# Licensed under the GNU Affero General Public License v3.0, see LICENSE.txt and NOTICE.txt.
# Forks and derived works have to keep the credit to SwitchRecomp by MZ Labs and the startup screen.
"""codegen.fused_flags against the plain translation, on the game's own functions: every function without calls, indirect
branches or runtime services in which a compare and its branch were fused, compiled both ways, run from the same random
states (registers, flags, memory committed on first touch, zeros) and compared whole afterwards: registers, flags and the
memory written. The local flags go back to c wherever they may still be read (returns included), so nothing may differ.
Windows only (the guest memory is a reservation committed by an exception handler).

  python tests/a64/fused_flags_diff.py ROOT GAME_FOLDER OUTDIR [functions] [seed]   -> OUTDIR/fused.c
  gcc -O2 -fno-strict-aliasing -fwrapv -ffp-contract=off -w -I ROOT/runtime OUTDIR/fused.c ROOT/runtime/cpu_helpers.c -lm -o fused
  ./fused
The module's flags (switchrecomp.module_cflags): without -fno-strict-aliasing a guest store and a load of another width to the
same bytes may be reordered, and the two builds differ for that reason alone."""
import os, sys, random
root, game, out = sys.argv[1:4]
count = int(sys.argv[4]) if len(sys.argv) > 4 else 400
random.seed(int(sys.argv[5]) if len(sys.argv) > 5 else 1)
sys.path.insert(0, root)
os.environ.pop('SWR_NO_FUSED_FLAGS', None)
import nxloader, codegen  # noqa: E402

mods = nxloader.load_program(game)[0]
prog = codegen.Program(mods)
prog.analyze(lambda s: None)


def usable(f):
    if len(f.addrs) > 3000: return False
    for a in f.addrs:
        w, r = prog.decode(a)
        if w is None or r is None: return False
        if isinstance(r, str):
            if 'c->rt' in r: return False
            continue
        if r[0] in ('b', 'bc') and r[-1] not in f.aset: return False
        if r[0] not in ('b', 'bc', 'ret'): return False
    return True


picked = []
for f in sorted(prog.funcs.values(), key=lambda f: f.start):
    s = list(f.addrs); sset = f.aset
    if not any(codegen.fused_flags(prog, s, i, f.leaders, sset) for i in range(len(s))): continue
    if usable(f): picked.append(f)
total = len(picked)
random.shuffle(picked); picked = sorted(picked[:count], key=lambda f: f.start)
fused_sites = 0
L = ['#include "cpu.h"', '#include <stdio.h>', '#include <string.h>', '#include <stdlib.h>', '#include <windows.h>',
     'static void left(CPU* c, u64 pc){ (void)c; (void)pc; ExitThread(3); }', 'GuestFn swr_interp_entry=left;']
for f in picked:
    s = list(f.addrs)
    fused_sites += sum(1 for i in range(len(s)) if codegen.fused_flags(prog, s, i, f.leaders, f.aset))
    name = f.name
    for off, suffix in ((True, '_a'), (False, '_b')):
        codegen._FUSE_OFF = off; f.name = name + suffix
        L.append(codegen.emit_function(prog, f, {}))
    f.name = name
codegen._FUSE_OFF = False
L.append('typedef void (*RF)(CPU* RESTRICT, u64);')
L.append('static const RF FA[]={%s};' % ','.join(f.name + '_a' for f in picked))
L.append('static const RF FB[]={%s};' % ','.join(f.name + '_b' for f in picked))
L.append('static const u64 E[]={%s};' % ','.join('0x%xull' % f.start for f in picked))
L.append(r'''
#define SPAN (1ull<<40)
#define CHUNK (1ull<<16)
static u8* g_base[2]; static u32* g_touched[2]; static int g_nt[2];
/* the build running: its own reservation only, the two can be next to each other and a run past the end of one must not
   land in the other */
static volatile int g_cur;
static LONG WINAPI veh(EXCEPTION_POINTERS* e){
  if(e->ExceptionRecord->ExceptionCode!=EXCEPTION_ACCESS_VIOLATION) return EXCEPTION_CONTINUE_SEARCH;
  u8* a=(u8*)e->ExceptionRecord->ExceptionInformation[1];
  do { int k=g_cur; if(a>=g_base[k] && a<g_base[k]+SPAN){
    /* the chunk and the next one: an access across the boundary can be reported at its first byte, in a chunk already committed */
    u64 ch=(u64)(a-g_base[k])/CHUNK; if(g_nt[k]>=59998) break;
    if(!VirtualAlloc(g_base[k]+ch*CHUNK,2*CHUNK,MEM_COMMIT,PAGE_READWRITE)) break;
    g_touched[k][g_nt[k]++]=(u32)ch; g_touched[k][g_nt[k]++]=(u32)ch+1; return EXCEPTION_CONTINUE_EXECUTION; } } while(0);
  e->ContextRecord->Rsp=(e->ContextRecord->Rsp&~15ull)-8; e->ContextRecord->Rip=(DWORD64)(void*)ExitThread; e->ContextRecord->Rcx=2;
  return EXCEPTION_CONTINUE_EXECUTION; }
typedef struct { RF f; u64 e; CPU* c; } Job;
static DWORD WINAPI run_(void* p){ Job* j=p; j->f(j->c,j->e); return 0; }
static int run(RF f, u64 e, CPU* c, DWORD ms){   /* 0 returned, 1 too long, 2 fault outside the guest memory, 3 left the function */
  Job j={f,e,c}; HANDLE t=CreateThread(NULL,1<<20,run_,&j,0,NULL); DWORD r=WaitForSingleObject(t,ms);
  if(r==WAIT_TIMEOUT){ TerminateThread(t,1); WaitForSingleObject(t,INFINITE); CloseHandle(t); return 1; }
  DWORD code=0; GetExitCodeThread(t,&code); CloseHandle(t); return (int)code; }
/* the whole reservation: a run stopped for taking too long can be stopped inside the handler, its chunk committed but not listed */
static void reset(int k){ VirtualFree(g_base[k],SPAN,MEM_DECOMMIT); g_nt[k]=0; }
/* equal, or the same NaN but for its sign: with two NaN operands x86 returns the first one, and GCC may swap the operands of a
   commutative operation differently in the two builds (a translation choice that exists without fusion) */
static int nan64(u64 x){ return (x&0x7FF0000000000000ull)==0x7FF0000000000000ull && (x<<12); }
static int nan32(u32 x){ return (x&0x7F800000u)==0x7F800000u && (x<<9); }
static int same64(u64 x, u64 y){ u64 d=x^y; if(!d) return 1;
  if(d==1ull<<63 && nan64(x)) return 1;
  if((d&~0x8000000080000000ull)==0 && (!(d&0x80000000u) || nan32((u32)x)) && (!(d>>63) || nan32((u32)(x>>32)))) return 1;
  return 0; }
static int same(const void* p, const void* q, u64 bytes){ const u64* a=p; const u64* b=q; for(u64 i=0;i<bytes/8;i++) if(!same64(a[i],b[i])) return 0; return 1; }
/* memory: a NaN stored at any alignment, so only its sign byte may differ, by its top bit */
static int same_bytes(const u8* a, const u8* b, u64 bytes){ for(u64 i=0;i<bytes;i++) if(a[i]!=b[i] && (a[i]^b[i])!=0x80) return 0; return 1; }
static int cmpu(const void* a, const void* b){ u32 x=*(const u32*)a, y=*(const u32*)b; return x<y? -1 : x>y; }
/* sorted, each chunk once: an access across two chunks can fault twice on the same one, depending on how the compiler split it */
static void uniq(int k){ qsort(g_touched[k],g_nt[k],4,cmpu); int m=0; for(int i=0;i<g_nt[k];i++) if(!m || g_touched[k][m-1]!=g_touched[k][i]) g_touched[k][m++]=g_touched[k][i]; g_nt[k]=m; }
static u64 s_=0x9E3779B97F4A7C15ull; static u64 rnd(void){ s_^=s_<<13; s_^=s_>>7; s_^=s_<<17; return s_; }
static u64 value(void){ u64 k=rnd()%8; return k<4? rnd()%65 : k<5? (u64)-(i64)(rnd()%65) : k<7? (rnd()&((1ull<<38)-1)&~7ull)+0x100000 : rnd(); }
int main(void){
  for(int k=0;k<2;k++){ g_base[k]=VirtualAlloc(NULL,SPAN,MEM_RESERVE,PAGE_NOACCESS); g_touched[k]=malloc(60000*4); if(!g_base[k]){ puts("no reservation"); return 2; } }
  AddVectoredExceptionHandler(1,veh);
  int n=(int)(sizeof E/sizeof E[0]), runs=0, skipped=0, bad=0;
  for(int i=0;i<n;i++) for(int rep=0;rep<12;rep++){
    static CPU a, b, a2; memset(&a,0,sizeof a);
    for(int r=0;r<31;r++) a.x[r]=value();
    a.x[31]=0x200000000ull+(rnd()%4096)*16; a.x[30]=0x4321; a.n=rnd()&1; a.z=rnd()&1; a.cf=rnd()&1; a.vf=rnd()&1;
    for(int r=0;r<32;r++){ a.v[r].d[0]=value(); a.v[r].d[1]=value(); }
    b=a; a2=a; a.mem=g_base[0]; b.mem=g_base[1]; a2.mem=g_base[1];
    g_cur=0; int ra=run(FA[i],E[i],&a,300);
    /* the plain build again, on the other reservation: a guest address far enough out lands in host memory past the reservation,
       readable or not depending on where it starts. A run that does not give the same registers there depends on that memory */
    if(!ra){ g_cur=1; if(run(FA[i],E[i],&a2,10000) || memcmp(a.x,a2.x,sizeof a.x) || a.n!=a2.n || a.z!=a2.z || a.cf!=a2.cf || a.vf!=a2.vf) ra=4; reset(1); }
    g_cur=1; int rb= ra==0? run(FB[i],E[i],&b,10000) : -1;   /* the fused one gets far longer: timing is not what is compared */
    if(ra){ skipped++; reset(0); reset(1); continue; }
    runs++;
    int diff= rb!=0;
    if(!diff){ a.mem=b.mem=NULL;
      if(memcmp(a.x,b.x,sizeof a.x) || a.pc!=b.pc || a.n!=b.n || a.z!=b.z || a.cf!=b.cf || a.vf!=b.vf || !same(a.v,b.v,sizeof a.v) || a.fpsr!=b.fpsr) diff=1; }
    /* the memory written: every chunk either touched, a chunk only one of them committed reads as zeros in the other. The sets
       themselves may differ: a load whose value is never used can be left out by the compiler in one build and not the other */
    if(!diff){ uniq(0); uniq(1);
      for(int k=0;k<2 && !diff;k++) for(int t=0;t<g_nt[k] && !diff;t++){ u64 ch=g_touched[k][t];
        int other= bsearch(&g_touched[k][t],g_touched[1-k],g_nt[1-k],4,cmpu)!=NULL;
        if(other){ if(k==0 && !same_bytes(g_base[0]+ch*CHUNK,g_base[1]+ch*CHUNK,CHUNK)) diff=3; }
        else { const u64* q=(const u64*)(g_base[k]+ch*CHUNK); for(u64 w=0;w<CHUNK/8;w++) if(q[w]){ diff=2;
          if(getenv("FUSED_DIAG")) printf("  only in %s: chunk %llx, word %llu = %llx\n",k? "fused" : "plain",(unsigned long long)ch,(unsigned long long)w,(unsigned long long)q[w]);
          break; } } } }
    if(diff){ bad++; if(bad<30){ printf("MISMATCH %llx rep %d (%d, plain %d fused %d)\n",(unsigned long long)E[i],rep,diff,ra,rb);
      for(int r=0;r<32;r++) if(a.x[r]!=b.x[r]) printf("  x%d plain %llx fused %llx\n",r,(unsigned long long)a.x[r],(unsigned long long)b.x[r]);
      for(int r=0;r<32;r++) if(memcmp(&a.v[r],&b.v[r],16)) printf("  v%d plain %016llx %016llx fused %016llx %016llx\n",r,(unsigned long long)a.v[r].d[1],(unsigned long long)a.v[r].d[0],(unsigned long long)b.v[r].d[1],(unsigned long long)b.v[r].d[0]);
      if(a.fpsr!=b.fpsr) printf("  fpsr plain %x fused %x\n",a.fpsr,b.fpsr);
      printf("  nzcv plain %u%u%u%u fused %u%u%u%u, chunks %d / %d\n",a.n,a.z,a.cf,a.vf,b.n,b.z,b.cf,b.vf,g_nt[0],g_nt[1]);
      for(int t=0;t<g_nt[0] && t<g_nt[1] && t<8;t++) if(g_touched[0][t]!=g_touched[1][t]) printf("  chunk %d: %x / %x\n",t,g_touched[0][t],g_touched[1][t]); } }
    reset(0); reset(1); }
  printf("%d functions, %d runs compared, %d skipped (too long or outside memory): %s (%d mismatches)\n",n,runs,skipped,bad?"FAIL":"PASS",bad);
  return bad!=0; }
''')
os.makedirs(out, exist_ok=True)
open(os.path.join(out, 'fused.c'), 'w').write('\n'.join(L))
print('%d functions with a fused compare and no calls; testing %d, with %d fused compares' % (total, len(picked), fused_sites))
