/* Addresses of the port's features. USA values are the ones the runtime was written against;
 * Europe values are the same sites in SLES-02166 (Fear Effect) and SLES-03386 (Fear Effect 2),
 * found by matching the code and the instructions that form each data address. */
#include <string.h>
#include "hw.h"
#include "addrs.h"

static const FeAddrs FE2_US = {
    0, 1,
    0x80085590, 0x80082DDC, 0x80083020, 0x800854F0, 0x8008A514, 0x8008A47C, 0x8008A4AC,
    0x80031FE8, 0x800275B4, 0x800276FC, 0x80085448, 0x800665CC,
    0x800AF0C8, 0x80082E94, 0,
    0x800659FC, 0x800A4FDC, 0x800A4FB0, 0x800A4FB4,
    0x8004AD48, 0x8005A9D0, 0x8005A9E8, 0x80082E48,
    0x800B1CBC, 0x800B1DE8, 0x800BA79C, 0x800BB510, 0x800BB3C8, 0x800BB500, 0x8005BC20, 0x8007E260,
    0x800BA1A4, 0x800B06C0,
    0x8007B914, 0x80028450, 0x800AFE88, 0x8007B178, 0,
    0x800BC9DC, 0x800BC9DD, 0x800BC9DE, 0x800BC9D8, 0x800BCA78, 0x800BC9E8,
    0x80020CB0, 0x80073CBC, 0x80073CAC, 0x80082D38, 0x80020C98, 0x8001F710, 0x8001FF10, 0x80082D3C,
    {0x8004AA74, 0x8004A7DC, 0x8004A9E4, 0x8004AC48, 0x8004AC74},
    0x8008A828, 0x80039778, 0x8003CCB0, 0x80033F00,
    0, 0
};
static const FeAddrs FE2_EU = {
    0, 1,
    0x80085398, 0x80082BE4, 0x80082E28, 0x800852F8, 0x8008A31C, 0x8008A284, 0x8008A2B4,
    0x80031E10, 0x80027444, 0x8002758C, 0x80085250, 0x800663D4,
    0x800AEED0, 0x80082C9C, 0,
    0x80065804, 0x800A4DE4, 0x800A4DB8, 0x800A4DBC,
    0x8004AB70, 0x8005A7F8, 0x8005A810, 0x80082C50,
    0x800B1AC4, 0x800B1BF0, 0x800BA5A4, 0x800BB318, 0x800BB1D0, 0x800BB308, 0x8005BA28, 0x8007E068,
    0x800B9FAC, 0x800B04C8,
    0x8007B71C, 0x800282E0, 0x800AFC90, 0x8007AF80, 0,
    0x800BC7E4, 0x800BC7E5, 0x800BC7E6, 0x800BC7E0, 0x800BC880, 0x800BC7F0,
    0x80020A14, 0x80073AC4, 0x80073AB4, 0x80082B40, 0x800209FC, 0x8001F474, 0x8001FC74, 0x80082B44,
    {0x8004A89C, 0x8004A604, 0x8004A80C, 0x8004AA70, 0x8004AA9C},
    0x8008A630, 0x800395A0, 0x8003CAD8, 0x80033D28,
    0, 0x800827C8
};
static const FeAddrs FE1_US = {
    1, 0,
    0x800872D0, 0x80082B2C, 0x80082D60, 0x80087230, 0x8008C49C, 0x8008C404, 0x8008C434,
    0x8002E6C8, 0x80025EDC, 0x80025FF0, 0x80087188, 0x8006290C,
    0x800AF0A0, 0x80082BE8, 0x80082D6C,
    0x80061D3C, 0x800A4FB4, 0x80092F58, 0x80092F5C,
    0x80048C60, 0x80056BC8, 0x80056BEC, 0,
    0, 0, 0, 0, 0, 0, 0x80057D30, 0x8007A1C8,
    0, 0,
    0x80077804, 0x80026830, 0x800AF7EC, 0, 0x800B4B21,
    0, 0, 0, 0, 0, 0,
    0x8001FB5C, 0x8006FB2C, 0x8006FB1C, 0x80082AB0, 0x8001FB44, 0x8001EC5C, 0x8001F1E4, 0x80082AB4,
    {0, 0, 0, 0, 0},
    0x8008C740, 0x800352A0, 0x8003A36C, 0x8003051C,
    0x428, 0
};
static const FeAddrs FE1_EU = {
    1, 0,
    0x80087410, 0x80082C6C, 0x80082EA0, 0x80087370, 0x8008C5DC, 0x8008C544, 0x8008C574,
    0x8002E7EC, 0x80025D4C, 0x80025E60, 0x800872C8, 0x80062A4C,
    0x800AF1E0, 0x80082D28, 0x80082EAC,
    0x80061E7C, 0x800A50F4, 0x80093098, 0x8009309C,
    0x80048D98, 0x80056D08, 0x80056D2C, 0,
    0, 0, 0, 0, 0, 0, 0x80057E70, 0x8007A314,
    0, 0,
    0x80077950, 0x800266A0, 0x800AF92C, 0, 0x800B4CA5,
    0, 0, 0, 0, 0, 0,
    0x8001F91C, 0x8006FC6C, 0x8006FC5C, 0x80082BF0, 0x8001F904, 0x8001EA1C, 0x8001EFA4, 0x80082BF4,
    {0, 0, 0, 0, 0},
    0x8008C880, 0x800353C4, 0x8003A490, 0x80030640,
    0x418, 0x80082990
};

int fe_is_fe1(void) {
    return !strcmp(game_serial, "SLUS-00920") || !strncmp(game_serial, "SLUS-0105", 9)
        || !strncmp(game_serial, "SLES-0216", 9) || !strncmp(game_serial, "SLES-1216", 9)
        || !strncmp(game_serial, "SLES-2216", 9) || !strncmp(game_serial, "SLES-3216", 9);
}
int fe_is_fe2(void) {
    return !strncmp(game_serial, "SLUS-0126", 9) || !strncmp(game_serial, "SLUS-0127", 9)
        || !strncmp(game_serial, "SLES-0338", 9) || !strncmp(game_serial, "SLES-1338", 9)
        || !strncmp(game_serial, "SLES-2338", 9) || !strncmp(game_serial, "SLES-3338", 9);
}
int fe_europe(void) { return !strncmp(game_serial, "SLES-", 5); }
int fe_disc1(void) { return !strcmp(game_serial, "SLUS-01266") || !strcmp(game_serial, "SLES-03386"); }

const FeAddrs *fe_addrs(void) {
    if (fe_is_fe1()) return fe_europe() ? &FE1_EU : &FE1_US;
    if (fe_is_fe2()) return fe_europe() ? &FE2_EU : &FE2_US;
    return 0;
}

const char *fe_pack_serial(void) {
    static const char *fe1[4] = {"SLUS-00920", "SLUS-01056", "SLUS-01057", "SLUS-01058"};
    static const char *fe2[4] = {"SLUS-01266", "SLUS-01275", "SLUS-01276", "SLUS-01277"};
    if (fe_is_fe1()) return fe1[disc_current & 3];
    if (fe_is_fe2()) return fe2[disc_current & 3];
    return game_serial;
}
