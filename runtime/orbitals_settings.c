/* Orbitals PC Recomp, based on SwitchRecomp by MZ Labs. AGPL-3.0, see LICENSE.txt and NOTICE.txt. */
#include "rt.h"
#include "orbitals_buttons.h"

/* Each executable reads its secondary screen percentage from a float returned by AsVariableFloat.
   The instruction address and the slot that holds the float pointer move between builds. */
typedef struct {
  u8 build_id[32];
  u32 load, slot, adrp, ldr;
} OrbitalsSceneLayout;
static const OrbitalsSceneLayout scene_layouts[] = {
  {{0x0f,0x8e,0xf5,0x2c,0xf4,0xee,0xe3,0x76,0x28,0xf3,0x66,0xa5,0x39,0xd5,0xd6,0xad},
    0x2ddc5bc,0x9c48a30,0x90037368,0xf9451908},
  {{0xd6,0xef,0xcc,0x0a,0x51,0xc1,0xc7,0x92,0xe1,0xa8,0x3d,0x98,0x60,0x77,0xce,0x97},
    0x2ddd2c0,0x9c98a50,0xf00375c8,0xf9452908},
};
static u64 scene_slot, scene_target;
static int scene_request;
static int scene_applied;
static u32 scene_original;

#ifdef _WIN32
/* The validated guest build's native base of the Blueprint settings screen. CommonUI calls slot 171
   through the AOT dispatch table when it activates the widget. Filter by the object's primary vtable. */
enum { SETTINGS_VTABLE=0x8890a38, SETTINGS_ACTIVATE_SLOT=171, SETTINGS_ACTIVE=992 };
static u64 settings_guest_vtable;
static GuestFn settings_guest_activate;
void backend_game_settings_show(void);

static void orbitals_widget_activate(CPU* c,u64 pc){
  u64 widget=c->x[0];
  int settings=guest_span_readable(widget,SETTINGS_ACTIVE+1,8) && gr64(widget)==settings_guest_vtable &&
               !(*GP(widget+SETTINGS_ACTIVE)&1);
  settings_guest_activate(c,pc);
  if(settings && guest_span_readable(widget,SETTINGS_ACTIVE+1,8) && gr64(widget)==settings_guest_vtable &&
     (*GP(widget+SETTINGS_ACTIVE)&1)) backend_game_settings_show();
}

/* SWR_MODULE_INTERFACE_BEGIN */
static void orbitals_widget_install(const SwrModInfo* mod){
  u64 vtable=mod->base+SETTINGS_VTABLE;
  u64 slot=vtable+SETTINGS_ACTIVATE_SLOT*sizeof(u64);
  if(slot-mod->base+sizeof(u64)>mod->size || !guest_span_readable(slot,sizeof(u64),8)) return;
  u64 relative=gr64(slot);
  if(relative<mod->text_off || relative-mod->text_off>=mod->text_size || (relative&3)) return;
  u64 pc=mod->base+relative;
  if(pc<g_code_lo || pc>=g_code_hi) return;
  GuestFn* entry=&g_disp[(pc-g_code_lo)/4];
  if(!*entry) return;
  settings_guest_vtable=vtable;
  settings_guest_activate=*entry;
  *entry=orbitals_widget_activate;
  LOG("Orbitals: PC Settings bound to the CommonUI widget activation\n");
}
/* SWR_MODULE_INTERFACE_END */
#endif

/* The docked platform code sets r.SetRes to 1920x1080. Its sink parses that string
   before resizing the viewport, so changing the result also resizes the HUD and composite. */
enum { PARSE_RES=SWR_ORBITALS_PARSE_RES };
static GuestFn parse_res_orig;

static void orbitals_parse_res(CPU* c,u64 pc){
  u64 px=c->x[1], py=c->x[2];
  parse_res_orig(c,pc);
  if(!g_opt_display_h || c->pc!=c->x[30] || !(c->x[0]&1) || !guest_span_writable(px,4,4) || !guest_span_writable(py,4,4)) return;
  if(gr32(px)!=1920 || gr32(py)!=1080) return;
  u32 w=(u32)g_opt_display_w, h=(u32)g_opt_display_h;
  memcpy(GP(px),&w,sizeof w);
  memcpy(GP(py),&h,sizeof h);
  static u32 reported_w, reported_h;
  if(w!=reported_w || h!=reported_h){
    reported_w=w; reported_h=h;
    LOG("Orbitals: system resolution 1920x1080 -> %ux%u (display_resolution)\n",w,h);
  }
}

/* display_resolution while playing: the next r.SetRes the game applies gets it (orbitals_parse_res) */
static GuestFn setres_sink_orig;
int orbitals_display_available(void){ return parse_res_orig!=NULL || setres_sink_orig!=NULL; }
static int movie_user_w, movie_user_h, movie_switched;   /* the TV resolution the player asked for, and whether a movie has the 16:9 one now */
static void display_apply(int w,int h,const char* why){
  extern void svc_display_changed(void);
  g_opt_display_w=w; g_opt_display_h=h; g_display_w=w; g_display_h=h;
  LOG("Orbitals: TV resolution %dx%d %s\n",w,h,why);
  svc_display_changed();
}
void orbitals_display_request(int w,int h){
  if(!orbitals_display_available() || w<1280 || h<720 || w>7680 || h>4320) return;
  movie_user_w=w; movie_user_h=h;
  if(movie_switched) return;   /* a movie is on: it is restored to this one afterwards */
  display_apply(w,h,"requested while playing");
}

/* The game stretches its full-screen movies (and what it draws over them: subtitles, "Hold B to skip") over the whole picture. On a wider
   one the present can squeeze the movie back to 16:9 but squeezes the subtitles with it. So for the length of a movie the game is given the
   16:9 resolution of the same height (2560x1080 -> 1920x1080, 3440x1440 and 5120x1440 -> 2560x1440) and its own picture again afterwards.
   Called by the present once a frame. NXRT_MOVIE_16X9=0 turns it off. */
void orbitals_movie_tick(void){
  extern int swr_movie_playing(void);
  static int enabled=-1;
  if(enabled<0){ const char* e=getenv("NXRT_MOVIE_16X9"); enabled=!(e && *e=='0'); }
  if(!enabled || !orbitals_display_available() || !g_opt_display_h) return;
  int playing=swr_movie_playing();
  if(playing && !movie_switched){
    int tall=g_opt_display_w*10==g_opt_display_h*16;
    if(!tall && g_opt_display_w*9<=g_opt_display_h*16*1.01) return;
    movie_user_w=g_opt_display_w; movie_user_h=g_opt_display_h; movie_switched=1;
    /* Keep the width of a 16:10 panel. Letterbox the movie and its subtitle canvas together. */
    if(tall) display_apply(movie_user_w,movie_user_w*9/16,"for a movie (16:9)");
    else display_apply(movie_user_h*16/9,movie_user_h,"for a movie (16:9)");
  } else if(!playing && movie_switched){
    movie_switched=0;
    display_apply(movie_user_w,movie_user_h,"after the movie");
  }
}

/* SWR_MODULE_INTERFACE_BEGIN */
static void orbitals_parse_res_install(const SwrModInfo* mod){
  if(!g_opt_display_h || !g_opt_docked || PARSE_RES<mod->text_off ||
     PARSE_RES-mod->text_off+8>mod->text_size) return;
  u64 pc=mod->base+PARSE_RES;
  if(pc<g_code_lo || pc>=g_code_hi || !guest_span_readable(pc,8,4)) return;
  if(gr32(pc)!=SWR_ORBITALS_PARSE_RES_INSN1 || gr32(pc+4)!=SWR_ORBITALS_PARSE_RES_INSN2) return;
  GuestFn* entry=&g_disp[(pc-g_code_lo)/4];
  if(!*entry || *entry==orbitals_parse_res || !code_dynamic_call(pc)) return;
  parse_res_orig=*entry;
  *entry=orbitals_parse_res;
  g_display_w=g_opt_display_w; g_display_h=g_opt_display_h;
  LOG("Orbitals: TV resolution %dx%d bound to r.SetRes\n",g_opt_display_w,g_opt_display_h);
}
/* SWR_MODULE_INTERFACE_END */

/* Without display_resolution at launch, the same binding (outside the module interface, which the AOT contract
   covers), so the TV resolution can change while playing; orbitals_parse_res passes 1920x1080 through until then */
static void orbitals_parse_res_live(const SwrModInfo* mod){
  if(g_opt_display_h || !g_opt_docked || parse_res_orig || PARSE_RES<mod->text_off || PARSE_RES-mod->text_off+8>mod->text_size) return;
  u64 pc=mod->base+PARSE_RES;
  if(pc<g_code_lo || pc>=g_code_hi || !guest_span_readable(pc,8,4)) return;
  if(gr32(pc)!=SWR_ORBITALS_PARSE_RES_INSN1 || gr32(pc+4)!=SWR_ORBITALS_PARSE_RES_INSN2) return;
  GuestFn* entry=&g_disp[(pc-g_code_lo)/4];
  if(!*entry || *entry==orbitals_parse_res || !code_dynamic_call(pc)) return;
  parse_res_orig=*entry;
  *entry=orbitals_parse_res;
  LOG("Orbitals: TV resolution 1920x1080 bound to r.SetRes (it can change while playing)\n");
}

/* Game 1.0.5 has no r.SetRes binding in its code. Its r.SetRes console sink (0xb5f4820, registered by 0xb5f4850, so
   reached through the dispatch table) copies the variable with IConsoleVariable::GetString (a virtual call) into a
   temporary FString and parses it (0xb5f3360). The GetString implementation's dispatch entry is wrapped once the variable
   exists; when it returns to the sink (0xb5f3f0c) with 1920x1080 and a TV resolution is requested, the copy says the
   requested one. Only that temporary copy changes. */
typedef struct { u8 build_id[16]; u32 sink, site, cvar; u32 sink_insn, site_insn0, site_insn1; } OrbitalsSetResLayout;
static const OrbitalsSetResLayout setres_layouts[]={
  {{0xd6,0xef,0xcc,0x0a,0x51,0xc1,0xc7,0x92,0xe1,0xa8,0x3d,0x98,0x60,0x77,0xce,0x97},
    0x35d3820,0x35d2f0c,0x9cd4ee8,0xd503237f,0xd63f0120,0xd0033808},
};
static GuestFn setres_get_orig;
static u64 setres_site, setres_cvar;

static void orbitals_setres_get(CPU* c,u64 pc){
  u64 lr=c->x[30], out=c->x[8];
  setres_get_orig(c,pc);
  if(lr!=setres_site || c->pc!=lr || !g_opt_display_h || !guest_span_readable(out,16,8)) return;
  u64 data=gr64(out); i32 num=(i32)gr32(out+8);
  if(num!=10 || !guest_span_writable(data,20,2)) return;   /* "1920x1080" and its terminator, UTF-16 */
  static const char from[]="1920x1080";
  for(int i=0;i<9;i++) if(*(u16*)GP(data+2u*i)!=(u16)from[i]) return;
  char to[16]; int n=snprintf(to,sizeof to,"%dx%d",g_opt_display_w,g_opt_display_h);
  if(n<3 || n>9) return;
  for(int i=0;i<=n;i++){ u16 ch=(u16)(i<n? to[i] : 0); memcpy(GP(data+2u*i),&ch,2); }
  static int reported_w, reported_h;
  if(reported_w!=g_opt_display_w || reported_h!=g_opt_display_h){
    reported_w=g_opt_display_w; reported_h=g_opt_display_h;
    LOG("Orbitals: system resolution 1920x1080 -> %s (display_resolution, r.SetRes sink)\n",to);
  }
}

static void orbitals_setres_sink(CPU* c,u64 pc){
  if(!setres_get_orig && guest_span_readable(setres_cvar,8,8)){
    u64 cvar=gr64(setres_cvar), vt=cvar && guest_span_readable(cvar,8,8)? gr64(cvar) : 0;
    u64 fn=vt && guest_span_readable(vt+216,8,8)? gr64(vt+216) : 0;
    if(fn>=g_code_lo && fn<g_code_hi && !(fn&3)){
      GuestFn* entry=&g_disp[(fn-g_code_lo)/4];
      extern GuestFn swr_interp_entry;
      if(*entry!=orbitals_setres_get){ setres_get_orig=*entry? *entry : swr_interp_entry; *entry=orbitals_setres_get; LOG("Orbitals: TV resolution bound to the r.SetRes sink\n"); }
    }
  }
  setres_sink_orig(c,pc);
}

static void orbitals_setres_install(const SwrModInfo* mod){
  if(!g_opt_docked || parse_res_orig || setres_sink_orig) return;
  for(unsigned j=0;j<sizeof setres_layouts/sizeof setres_layouts[0];j++){
    const OrbitalsSetResLayout* l=&setres_layouts[j];
    if(memcmp(mod->build_id,l->build_id,sizeof l->build_id)) continue;
    if(l->sink<mod->text_off || l->sink-mod->text_off+4>mod->text_size || l->site-mod->text_off+4>mod->text_size){
      LOG("Orbitals: r.SetRes sink outside the code (text %llx+%llx)\n",(unsigned long long)mod->text_off,(unsigned long long)mod->text_size); return; }
    u64 sink=mod->base+l->sink, site=mod->base+l->site;   /* the variable's pointer is in .bss, checked when the sink runs */
    if(!guest_span_readable(sink,4,4) || !guest_span_readable(site-4,8,4) ||
       gr32(sink)!=l->sink_insn || gr32(site-4)!=l->site_insn0 || gr32(site)!=l->site_insn1){
      LOG("Orbitals: the r.SetRes sink of this game build does not match (TV resolution unchanged)\n"); return; }
    if(sink<g_code_lo || sink>=g_code_hi){ LOG("Orbitals: r.SetRes sink outside the recompiled code\n"); return; }
    GuestFn* entry=&g_disp[(sink-g_code_lo)/4];
    extern GuestFn swr_interp_entry;
    setres_site=site; setres_cvar=mod->base+l->cvar;
    setres_sink_orig=*entry? *entry : swr_interp_entry;   /* not a listed entry: the interpreter runs it */
    *entry=orbitals_setres_sink;
    LOG("Orbitals: TV resolution %dx%d through the r.SetRes sink (it can change while playing)\n",
        g_opt_display_h? g_opt_display_w : 1920,g_opt_display_h? g_opt_display_h : 1080);
    return;
  }
  LOG("Orbitals: no r.SetRes sink layout for this game build\n");
}

static u64 orbitals_scene_slot(const SwrModInfo* mod, const OrbitalsSceneLayout* layout){
  if(layout->load<mod->text_off || layout->load-mod->text_off+12>mod->text_size ||
     layout->slot+8>mod->size) return 0;
  u64 load=mod->base+layout->load, slot=mod->base+layout->slot;
  if(!guest_span_readable(load,12,4) || !guest_span_readable(slot,8,8)) return 0;
  if(gr32(load)!=layout->adrp || gr32(load+4)!=layout->ldr || gr32(load+8)!=0xbd400100) return 0;
  return slot;
}

void orbitals_scene_init(void){
  int base_build=0;
  for(u32 i=0;i<g_mod->nmods;i++){
    const SwrModInfo* mod=&g_mod->mods[i];
    if(strcmp(mod->name,"main")) continue;
    const OrbitalsSceneLayout* base=&scene_layouts[0];
    base_build=!memcmp(mod->build_id,base->build_id,sizeof base->build_id);
    if(base_build){
#ifdef _WIN32
      orbitals_widget_install(mod);
#endif
      orbitals_parse_res_install(mod);
      orbitals_parse_res_live(mod);
      if(g_opt_docked && g_opt_display_h && !parse_res_orig)
        WARN("Orbitals: the requested TV resolution could not be bound to this module. Rebuild code if it came from an older kit.\n");
      { extern void orbitals_input_install(const SwrModInfo*); orbitals_input_install(mod); }
    }
    for(unsigned j=0;j<sizeof scene_layouts/sizeof scene_layouts[0];j++){
      const OrbitalsSceneLayout* layout=&scene_layouts[j];
      if(memcmp(mod->build_id,layout->build_id,sizeof layout->build_id)) continue;
      scene_slot=orbitals_scene_slot(mod,layout);
      if(scene_slot) LOG("Orbitals: internal 3D resolution control available\n");
      break;
    }
    break;
  }
  if(g_opt_docked && !base_build){
    for(u32 i=0;i<g_mod->nmods;i++) if(!strcmp(g_mod->mods[i].name,"main")) orbitals_setres_install(&g_mod->mods[i]);
    if(setres_sink_orig && g_opt_display_h){ g_display_w=g_opt_display_w; g_display_h=g_opt_display_h; }
    else if(g_opt_display_h) WARN("Orbitals: native TV resolution changes are unavailable for this game build. The game uses its original TV resolution.\n");
  }
}

int orbitals_scene_available(void){ return scene_slot!=0; }
int orbitals_scene_requested(void){ return __atomic_load_n(&scene_request,__ATOMIC_RELAXED); }

void orbitals_scene_request(int height){
  if(height==0 || height==540 || height==720 || height==900 || height==1080)
    __atomic_store_n(&scene_request,height,__ATOMIC_RELAXED);
}

void orbitals_scene_poll(void){
  int height=orbitals_scene_requested();
  if(!scene_slot || !g_frames) return;
  u64 value=__atomic_load_n((const u64*)GP(scene_slot),__ATOMIC_ACQUIRE);
  if(!guest_span_writable(value,sizeof(u32),sizeof(u32))) return;
  u32* bits=(u32*)GP(value);
  if(value!=scene_target){
    // Unreal can replace the live variable when it reinitializes its viewport.
    // Keep this variable's default separate from the previous object's value.
    scene_target=value;
    scene_applied=0;
  }
  if(height==scene_applied) return;
  if(!scene_applied) scene_original=__atomic_load_n(bits,__ATOMIC_RELAXED);
  u32 next=scene_original;
  if(height){
    float percent=height==540? 50.0f : height==720? 66.6667f : height==900? 83.3333f : 100.0f;
    memcpy(&next,&percent,sizeof next);
  }
  __atomic_store_n(bits,next,__ATOMIC_RELEASE);
  scene_applied=height;
  if(height) LOG("Orbitals: internal 3D resolution set to %dp\n",height);
  else LOG("Orbitals: restored the starting 3D resolution\n");
}

/* Camera projection. Unreal builds the perspective matrix with two calls of tan(half FOV) in two functions
   (1.0.5 addresses, main module at 0x8021000; 1.0.0 has the same instructions 0x940 bytes lower):
   - FMinimalViewInfo::CalculateProjectionMatrix (0xab14860), used when the camera constrains its aspect ratio, as
     Orbitals' gameplay camera does: M[0][0] = 1 / tan(h) (the call returning to fmov d1, #1.0; fdiv d10, d1, d0),
     M[1][1] = AspectRatio / tan(h) (returning to fdiv d1, d9, d0). Its caller CalculateProjectionMatrixGivenViewRectangle
     (0xab14a50, x19 = FSceneViewProjectionData) has already set the constrained view rectangle (+328) inside the view
     rectangle (+288): wider than the camera's ratio, the picture gets black bars at the sides.
   - CalculateProjectionMatrixGivenViewRectangle's own path without the constraint (MaintainXFOV: M[0][0] = 1 / tan(h),
     M[1][1] = width / height / tan(h)), which crops the top and bottom of a wider view.
   The functions are reached by direct branches, but tan is an SDK import, so its dispatch entry is wrapped and only
   these returns are changed:
   - fov: h scaled by the percentage (the matrix, culling and every screen projection follow it).
   - ultrawide_fov, only when display_resolution is wider than 16:9: a view that would fill the camera's ratio at
     1920x1080 gets the whole view rectangle, with tan(h) for M[0][0] multiplied by the view's ratio over the camera's
     (the vertical view stays, the sides widen: Hor+). The unconstrained path keeps the vertical FOV of 16:9 the same way.
     Views the game letterboxes or pillarboxes at 16:9 keep their bars. */
int g_opt_ultrawide_fov=1;
static int cam_fov_pct=100;
static GuestFn cam_tan_orig;
static u64 cam_c1, cam_c2, cam_u1, cam_u2;   /* the returns of the tan calls: constrained / unconstrained path */
static u64 cam_constrained_fn;                /* CalculateProjectionMatrix's entry, the target of its caller's bl */

void orbitals_camera_fov(int pct){
  if(pct<70) pct=70;
  if(pct>150) pct=150;
  __atomic_store_n(&cam_fov_pct,pct,__ATOMIC_RELAXED);
}
int orbitals_camera_fov_get(void){ return __atomic_load_n(&cam_fov_pct,__ATOMIC_RELAXED); }
/* Orbitals.ini's fov (Liftoff writes it on each launch) comes before the value the F10 panel saved */
static int cam_fov_from_ini;
void orbitals_camera_fov_ini(int pct){ orbitals_camera_fov(pct); cam_fov_from_ini=1; }
int orbitals_camera_fov_from_ini(void){ return cam_fov_from_ini; }
int orbitals_camera_available(void){ return cam_tan_orig!=NULL; }

static double cam_display_wide(void){   /* the display's ratio over 16:9, 1 when not wider */
  int dw=g_display_w, dh=g_display_h;
  if(!g_opt_ultrawide_fov || dw<=0 || dh<=0 || dw*9<=dh*16) return 1.0;
  return (double)dw*9.0/((double)dh*16.0);
}

/* the constrained path called from CalculateProjectionMatrixGivenViewRectangle: Hor+ scale for M[0][0], or 1 */
static double cam_constrained_wide(CPU* c){
  double wide=cam_display_wide();
  if(wide==1.0) return 1.0;
  u64 sp=c->x[31], view=c->x[20];
  if(!guest_span_readable(sp+40,40,8) || !guest_span_readable(view+88,8,4)) return 1.0;
  u64 ret=gr64(sp+48), pd=gr64(sp+72);   /* CalculateProjectionMatrix's frame: x30 at +48, its caller's x19 at +72 */
  if(!guest_span_readable(ret-4,4,4)) return 1.0;
  u32 bl=gr32(ret-4);
  if((bl>>26)!=0x25 || ret-4+((i64)((u64)(bl&0x3ffffff)<<38)>>36)!=cam_constrained_fn) return 1.0;
  if(!guest_span_writable(pd+288,56,4)) return 1.0;
  i32 r[4], k[4]; memcpy(r,GP(pd+288),16); memcpy(k,GP(pd+328),16);
  float ar; memcpy(&ar,GP(view+92),4);
  double w=r[2]-r[0], h=r[3]-r[1];
  if(w<=0 || h<=0 || !(ar>0.1f) || !(ar<10.0f)) return 1.0;
  double a=w/h, native=a/wide;   /* the view's ratio now and at 1920x1080 */
  if(a<=ar*1.001 || native>ar*1.01) return 1.0;   /* letterboxed, or pillarboxed by the game at 16:9: unchanged */
  memcpy(GP(pd+328),r,16);       /* the whole view rectangle */
  static unsigned reported;
  if(!__atomic_exchange_n(&reported,1,__ATOMIC_RELAXED))
    LOG("Orbitals: %dx%d view (camera ratio %.3f, rectangle %d,%d %d,%d) widened to %.3f (ultrawide_fov)\n",
        g_display_w,g_display_h,(double)ar,k[0],k[1],k[2],k[3],a);
  return a/ar;
}

/* The present numbers of the last camera projection of each kind (the hook below only runs for the 3D scene's cameras). The title and the main menu are
   scenes on the constrained path with no gameplay camera next to them (the gameplay and cutscene cameras use the plain one): at 16:9 in the middle,
   with the sides of a wider picture smeared (a red band, a stretched floor). swr_ultrawide_ui_only tells the present to show the middle 16:9,
   which is the view the game made for a 16:9 screen (a Hor+ view keeps its middle) */
uint64_t nxrt_nvn_presents(void);
static volatile uint64_t cam_last_cons, cam_last_plain;
int swr_ultrawide_ui_only(void){
  if(!cam_tan_orig) return 0;                                    /* no camera hook in this game build: nothing known, nothing changed */
  uint64_t now=nxrt_nvn_presents(), cons=__atomic_load_n(&cam_last_cons,__ATOMIC_RELAXED), plain=__atomic_load_n(&cam_last_plain,__ATOMIC_RELAXED);
  return cons && now<=cons+45 && (!plain || now>plain+45);       /* three quarters of a second at 60 FPS */
}

static void orbitals_cam_tan(CPU* c,u64 pc){
  u64 lr=c->x[30];
  int constrained=lr==cam_c1 || lr==cam_c2, plain=lr==cam_u1 || lr==cam_u2;
  if(!constrained && !plain){ cam_tan_orig(c,pc); return; }
  __atomic_store_n(constrained? &cam_last_cons : &cam_last_plain,nxrt_nvn_presents(),__ATOMIC_RELAXED);
  int pct=__atomic_load_n(&cam_fov_pct,__ATOMIC_RELAXED);
  double h=c->v[0].df[0], scale=1.0;
  if(pct!=100 && h>0 && h<1.5){
    double hn=h*pct/100.0;
    if(hn>1.4) hn=1.4;   /* under 160 degrees */
    c->v[0].df[0]=hn;
  }
  if(lr==cam_c1) scale=cam_constrained_wide(c);
  else if(plain && c->v[10].df[0]!=1.0) scale=cam_display_wide();   /* Y multiplier 1: the game keeps the vertical FOV already */
  { static int dbg=-1; if(dbg<0) dbg=getenv("SWR_TRACE_CAM")!=NULL;   /* a camera path that starts or resumes after a gap (kind 1/2: constrained, 3/4: plain) */
    if(dbg){ static uint64_t last[5]; int k=lr==cam_c1? 1 : lr==cam_c2? 2 : lr==cam_u1? 3 : 4; uint64_t now=nxrt_nvn_presents();
      if(now>last[k]+30){ LOG("[cam] present %llu: path %d (gap %llu) scale %.3f h %.3f\n",(unsigned long long)now,k,(unsigned long long)(now-last[k]),scale,h); } last[k]=now; } }
  cam_tan_orig(c,pc);
  if(c->pc==lr && scale!=1.0) c->v[0].df[0]*=scale;
}

/* the instructions at the return of the first tan call of each path */
static const u32 cam_sig_c[]={0x1e6e1001,0x1e60182a,0x1e604100,0,0x1e601921};   /* fmov d1,#1.0; fdiv d10,d1,d0; fmov d0,d8; bl tan; fdiv d1,d9,d0 */
static const u32 cam_sig_u[]={0x1e601929,0x1e604100,0,0x1e601940};              /* fdiv d9,d9,d0; fmov d0,d8; bl tan; fdiv d0,d10,d0 */
static const u32 cam_off_c[]={0x2af3984 /* 1.0.5 */, 0x2af3044 /* 1.0.0 */};
static const u32 cam_off_u[]={0x2af3cc8, 0x2af3388};
static u64 bl_target(u64 a){ u32 w=gr32(a); return (w>>26)==0x25? a+((i64)((u64)(w&0x3ffffff)<<38)>>36) : 0; }
static u64 cam_site(const SwrModInfo* mod,const u32* offs,const u32* sig,int n){
  for(int j=0;j<2;j++){
    u64 off=offs[j];
    if(off<mod->text_off+4 || off-mod->text_off+4u*n>mod->text_size) continue;
    u64 a=mod->base+off;
    if(!guest_span_readable(a-4,4u*n+4,4)) continue;
    int ok=1;
    for(int i=0;i<n && ok;i++) ok= sig[i]? gr32(a+4u*i)==sig[i] : 1;
    u64 t1=bl_target(a-4), t2=0;
    for(int i=0;i<n;i++) if(!sig[i]) t2=bl_target(a+4u*i);
    if(ok && t1 && t1==t2) return a;
  }
  return 0;
}

void orbitals_camera_install(void){
  extern u64 hle_symbol(const char*);
  const SwrModInfo* main_mod=NULL;
  for(u32 i=0;i<g_mod->nmods;i++) if(!strcmp(g_mod->mods[i].name,"main")) main_mod=&g_mod->mods[i];
  if(!main_mod) return;
  u64 c1=cam_site(main_mod,cam_off_c,cam_sig_c,5), u1=cam_site(main_mod,cam_off_u,cam_sig_u,4);
  if(!c1 || !u1){ LOG("Orbitals: camera projection not found in this game build (fov and ultrawide_fov off)\n"); return; }
  u64 tan_pc=hle_symbol("tan");
  if(!tan_pc || tan_pc<g_code_lo || tan_pc>=g_code_hi || (tan_pc&3)){ LOG("Orbitals: tan not found (fov and ultrawide_fov off)\n"); return; }
  GuestFn* entry=&g_disp[(tan_pc-g_code_lo)/4];
  if(!*entry || *entry==orbitals_cam_tan) return;
  cam_c1=c1; cam_c2=c1+16; cam_u1=u1; cam_u2=u1+12;
  cam_constrained_fn=c1-0x124;   /* CalculateProjectionMatrix's entry in both builds */
  cam_tan_orig=*entry; *entry=orbitals_cam_tan;
  LOG("Orbitals: camera projection hooks at %llx and %llx (fov %d%%, ultrawide_fov %d)\n",(unsigned long long)c1,(unsigned long long)u1,
      orbitals_camera_fov_get(),g_opt_ultrawide_fov);
}
