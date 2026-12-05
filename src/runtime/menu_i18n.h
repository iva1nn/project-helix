/* The port's options menu, in the language the player picked on the Europe disc.
 * English, Spanish and Italian are Fear Effect 1. English, French and German are Fear Effect 2.
 * Page titles stay within ASCII: the title face is baked for the basic letters. */
#pragma once

enum {
    S_OPTIONS, S_SOUND_P, S_CONTROLS_P, S_GAME_P, S_VISUALS_P, S_KEYS_P, S_PAD_P, S_LAYOUT_P,
    S_PAUSED, S_CHEATS_P, S_QUIT_Q,
    S_SOUND, S_CONTROLS, S_GAME, S_VISUALS, S_CLOSE, S_BACK,
    S_OUTPUT, S_STEREO, S_MONO, S_MASTER, S_PORTVOL, S_KEYS, S_PAD,
    S_MOVE, S_DIR, S_TANK, S_CTLTYPE, S_3D, S_CLASSIC, S_VIB, S_LAYOUT, S_PRESET,
    S_PRE0, S_PRE1, S_PRE2, S_PRE3,
    S_DIFF, S_HARD, S_NORMAL, S_SUBS, S_AUTODRAW, S_BEACON, S_CREDITS, S_GALLERY,
    S_REMASTER, S_FILL, S_SMOOTH, S_DISPLAY, S_FS, S_WIN,
    S_BLOOM, S_BLOOMI, S_VIG, S_VIGS, S_GRAIN, S_GRAINS, S_CRT, S_ON, S_OFF,
    S_LAY1, S_LAY2, S_LAY0,
    S_RESET, S_RESUME, S_CHEATS, S_HEALTH, S_AMMO, S_QUIT, S_NO, S_YES,
    S_ACT0, S_ACT1, S_ACT2, S_ACT3, S_ACT4, S_ACT5, S_ACT6, S_ACT7,
    S_CROSS, S_TRI, S_SQUARE, S_CIRCLE,
    S_PT00, S_PT01, S_PT10, S_PT11, S_PT20, S_PT21, S_PT30, S_PT31,
    S_HINT_KEYS, S_HINT_ROOT, S_HINT_PAUSE, S_HINT_QUIT, S_HINT,
    S_RESET_DEF, S_PRESS_KEY, S_PRESS_BTN, S_NO_PAD, S_LOST,
    S_CREDITS_DOT, S_GALLERY_DOT,
    S_OSD_RESET, S_OSD_DIR, S_OSD_TANK, S_OSD_ON, S_OSD_OFF, S_OSD_LAYOUT,
    S_OSD_GALLERY, S_OSD_NOCRED, S_OSD_NOGAL, S_OSD_DEFAULTS,
    S_B_SELECT, S_B_L3, S_B_R3, S_B_START, S_B_UP, S_B_RIGHT, S_B_DOWN, S_B_LEFT,
    S_B_L2, S_B_R2, S_B_L1, S_B_R1, S_B_TRI, S_B_CIR, S_B_CROSS, S_B_SQ,
    S_B_LSU, S_B_LSD, S_B_LSL, S_B_LSR, S_B_RSU, S_B_RSD, S_B_RSL, S_B_RSR, S_B_ANALOG,
    S_B_ACTC, S_B_ACTR, S_B_ACTO, S_B_ACTF, S_B_SAVE, S_B_LOAD, S_B_NEXT, S_B_PREV, S_B_MENU,
    S_PAD_A, S_PAD_B, S_PAD_X, S_PAD_Y, S_PAD_BACK, S_PAD_START, S_PAD_GUIDE, S_PAD_L3, S_PAD_R3,
    S_PAD_L1, S_PAD_R1, S_PAD_L2, S_PAD_R2, S_PAD_UP, S_PAD_DOWN, S_PAD_LEFT, S_PAD_RIGHT,
    S_PAD_TOUCH, S_PAD_SHARE,
    S_ST_SLOT, S_ST_WHEN, S_ST_BAD, S_ST_CLOSE, S_ST_SAVED, S_ST_FAIL, S_ST_NOPOINT, S_ST_EMPTY, S_ST_ERR, S_ST_LOADED,
    S_N
};

int menu_lang(void);
const char *T(int id);
/* a keyboard name from SDL, in the selected language; unknown names stay as SDL wrote them */
const char *menu_key_name(const char *sdl);
