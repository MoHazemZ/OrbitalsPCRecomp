/* Orbitals PC Recomp. GNU AGPL v3.0 with the additional terms of NOTICE.txt. */
#ifndef ORBITALS_SETTINGS_CHOICES_H
#define ORBITALS_SETTINGS_CHOICES_H

enum { SETTINGS_PREVIEW_SECONDS=15 };
static const int settings_window_sizes[]={540,720,900,1080};
static const int settings_scene_sizes[]={0,540,720,900,1080};
static const int settings_tv_sizes[][2]={
  {1920,1080},{2560,1440},{2880,1620},{3200,1800},{3840,2160},
  {2560,1080},{3440,1440},{3840,1080},{5120,1440},
  {1280,800},{1920,1200},{2560,1600}
};
static const char* const settings_corner_names[]={"Top left","Top right","Bottom left","Bottom right"};
enum UpscaleMode { UPSCALE_STANDARD, UPSCALE_SHARP, UPSCALE_FSR1, UPSCALE_COUNT };
static const char* const settings_upscale_names[]={"Standard","Sharp","FSR 1 (EASU)"};

static inline int settings_upscale_valid(int mode){ return mode>=0 && mode<UPSCALE_COUNT; }

static inline int settings_size_index(const int* choices,int count,int height){
  for(int i=0;i<count;i++) if(choices[i]==height) return i;
  return -1;
}
static inline int settings_tv_index(int width,int height){
  for(unsigned i=0;i<sizeof settings_tv_sizes/sizeof *settings_tv_sizes;i++)
    if(settings_tv_sizes[i][0]==width && settings_tv_sizes[i][1]==height) return i;
  return -1;
}
static inline const char* settings_tv_aspect(int width,int height){
  if(width*9==height*16) return "16:9";
  if(width*10==height*16) return "16:10";
  return width>=3*height?"32:9":"21:9";
}

#endif
