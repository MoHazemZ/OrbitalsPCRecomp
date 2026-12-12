# SwitchRecomp - Copyright 2026 MZ Labs
# Licensed under the GNU Affero General Public License v3.0, see LICENSE.txt and NOTICE.txt.
# Forks and derived works have to keep the credit to SwitchRecomp by MZ Labs and the startup screen.
"""The SDK routines codegen.HOST_ROUTINES hands to the host (memmove, memset) against their own translation: random
sizes (0 to 4 KB, more often small), alignments and overlaps in both directions; both must leave the same memory and x0.

  python tests/a64/host_routines_diff.py ROOT EXEFS OUTDIR   -> OUTDIR/routines.c
  gcc -O2 -w -I ROOT/runtime OUTDIR/routines.c -o routines && ./routines"""
import os, sys, importlib.util
root, exefs, out = sys.argv[1:4]
sys.path.insert(0, root)
os.environ.pop('SWR_NO_HOST_ROUTINES', None)
import nxloader, codegen  # noqa: E402

mods = [nxloader.load_nso(os.path.join(exefs, name), name) for name in ('sdk',)]
for m in mods: m.base = 0x10000000
prog = codegen.Program(mods)
routines = dict(prog.host_routines)
if len(routines) != len(codegen.HOST_ROUTINES):
    sys.exit('found %d of %d routines' % (len(routines), len(codegen.HOST_ROUTINES)))
funcs = {}
for m in mods:
    for name, info, shn, val, size in m.symlist:
        a = m.base + val
        if a in routines and a not in funcs:
            funcs[a] = codegen.Func(a, range(a, a + size, 4), m)
prog.funcs = funcs; prog.extra_entries = set(); prog.compute_leaders()
prog.host_routines = {}   # the translation itself is the reference
L = ['#include "cpu.h"', '#include <stdio.h>', '#include <string.h>', '#include <stdlib.h>',
     'static void left(CPU* c, u64 pc){ (void)c; printf("left the routine for %llx\\n",(unsigned long long)pc); exit(2); }',
     'GuestFn swr_interp_entry=left;']
for f in funcs.values():
    L.append('void %s(CPU* RESTRICT c, u64 e);' % f.name)
for f in funcs.values():
    L.append(codegen.emit_function(prog, f, funcs))
L.append('typedef void (*RF)(CPU* RESTRICT, u64);')
L.append('static const RF F[]={%s};' % ','.join(f.name for f in funcs.values()))
L.append('static const u64 E[]={%s};' % ','.join('0x%xull' % a for a in funcs))
L.append('static const int SET[]={%s};' % ','.join('1' if routines[a] == 'memset' else '0' for a in funcs))
L.append(r'''
static u64 s_=0x9E3779B97F4A7C15ull; static u64 rnd(void){ s_^=s_<<13; s_^=s_>>7; s_^=s_<<17; return s_; }
#define MEMN 16384
static u8 m1[MEMN], m2[MEMN];
static u64 size(void){ u64 r=rnd()%8; return r<4? rnd()%33 : r<6? rnd()%257 : rnd()%4097; }
int main(void){ static CPU a; int bad=0, n=0;
  for(int i=0;i<(int)(sizeof E/sizeof E[0]);i++) for(int rep=0;rep<200000;rep++){
    u64 len=size(), dst=64+rnd()%(MEMN/2), src;
    u64 near=rnd()%4; src= near==0? dst+rnd()%64 : near==1? (dst>64? dst-rnd()%64 : dst) : 64+rnd()%(MEMN/2);
    u64 val=rnd(); if(rnd()%3==0) val&=~0xFFull;   /* zero fills take memset's DC ZVA path */
    for(int k=0;k<MEMN;k++) m1[k]=(u8)rnd(); memcpy(m2,m1,MEMN);
    memset(&a,0,sizeof a); a.mem=m1; for(int r=0;r<31;r++) a.x[r]=rnd(); a.x[0]=dst; a.x[1]=SET[i]? val : src; a.x[2]=len; a.x[30]=0x1234;
    F[i](&a,E[i]); n++;
    if(SET[i]) memset(m2+dst,(int)(u8)val,len); else memmove(m2+dst,m2+src,len);
    if(memcmp(m1,m2,MEMN) || a.x[0]!=dst || a.pc!=0x1234){ bad++; if(bad<20) printf("MISMATCH routine %d len %llu dst %llu src %llu\n",i,
      (unsigned long long)len,(unsigned long long)dst,(unsigned long long)src); } }
  printf("%d routines, %d calls: %s (%d mismatches)\n",(int)(sizeof E/sizeof E[0]),n,bad?"FAIL":"PASS",bad); return bad!=0; }
''')
os.makedirs(out, exist_ok=True)
open(os.path.join(out, 'routines.c'), 'w').write('\n'.join(L))
print('%d routines: %s' % (len(funcs), ', '.join('%s %x' % (routines[a], a) for a in funcs)))
