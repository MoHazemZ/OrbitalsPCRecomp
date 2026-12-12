/* The tabulated reciprocal and reciprocal square root estimates equal the ARM ARM's formulas for every table index, and the
   helpers built on them run over every f32 exponent. cc -O1 -Iruntime -DSWR_ESTIMATE_FORMULAS tests/test_estimates.c -lm */
#include <stdio.h>
#include <stdlib.h>
#include "../runtime/cpu_helpers.c"

int main(void){
  for(u32 a=256;a<512;a++) if(recip_est(a)!=recip_est_formula(a)){ printf("recip %u\n",a); return 1; }
  for(u32 a=128;a<512;a++) if(rsqrt_est(a)!=rsqrt_est_formula(a)){ printf("rsqrt %u\n",a); return 1; }
  /* every f32 exponent and a spread of mantissas through the helpers (no crash, no out-of-range index) */
  u32 seen=0;
  for(u32 e=0;e<256;e++) for(u32 f=0;f<(1u<<23);f+=997){ u32 b=(e<<23)|f; f32 x; memcpy(&x,&b,4); (void)fp_recpe32(x); (void)fp_rsqrte32(x); seen++; }
  puts("estimates: ok"); return seen? 0:1; }
