/* Which game and edition is running, and the RAM addresses the port's features use.
 * The Europe executables are the USA engine with the code and data moved; a build made from
 * Europe discs only contains the Europe functions, so every hook and RAM watch goes through here. */
#pragma once
#include <stdint.h>

int fe_is_fe1(void);
int fe_is_fe2(void);
int fe_europe(void);
int fe_disc1(void); /* Fear Effect 2 disc 1, the code-door panel */

typedef struct FeAddrs {
    int fe1, state_from_gp;
    uint32_t pad_held, player_ptr, game_flags, pause_word, cam_obj, cam_target, cam_roll;
    uint32_t update_fn, part_fn, skin_fn, buf_word, vsync;
    uint32_t overlay_base, wanted_disc, module_word;
    uint32_t st_get, str_frame, buf0, buf1;
    uint32_t text_fn, sub0, sub1, glyph_base;
    uint32_t tile_press, tile_store, tile_count, tile_order, desc_lo, desc_hi, vlc, vlc_ctx;
    uint32_t panel_list, panel_loop;
    uint32_t opt_base, opt_boot, opt_frame, opt_default, menu_byte;
    uint32_t shell_now, shell_tgt, shell_sub, shell_flag, gallery, exit_row;
    uint32_t cdmix, stereo_fn, mono_fn, vol_word, vol_fn, music_fn, music2, snd_id;
    uint32_t agent[5];
    uint32_t area, zone, room_change, room_logic;
    uint32_t glyph_gp; /* FE1: gp offset of the text routine's primitive pointer (USA 0x428, Europe 0x418) */
    uint32_t lang_byte; /* Europe: the language letter the shell stores (E/S/I or E/F/G); 0 on USA */
} FeAddrs;

const FeAddrs *fe_addrs(void);
/* the texture-pack folder for this disc: the USA serial, which is how the asset packs are filed */
const char *fe_pack_serial(void);
