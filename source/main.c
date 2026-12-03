#include <gccore.h>
#include <ogc/si.h>
#include <stdio.h>
#include <string.h>

static void *xfb;
static GXRModeObj *rmode;

#define JVS_TEST_BIT 0x80
#define DI_BASE ((volatile u32 *)0xCC006000)
#define DI_STATUS       0
#define DI_COVER        1
#define DI_COMMAND_0    2
#define DI_COMMAND_1    3
#define DI_COMMAND_2    4
#define DI_DMA_ADDRESS  5
#define DI_DMA_LENGTH   6
#define DI_CONTROL      7

#define TRIFORCE_DI_READ 0xA8u
#define TRIFORCE_DI_SEED 1u
#define TRIFORCE_RESET_FLAG ((volatile u32 *)0x811FFF00)
#define SAVE_REGION_START ((volatile u32 *)0x812FDFF0)
#define SAVE_REGION_END   ((volatile u32 *)0x812FDFEC)
#define APploader_HEADER_OFFSET 0x2440u
#define APploader_BODY_ADDRESS 0x81300000u
#define APploader_MAX_BODY 0x00100000u

// SegaBoot secondary-apploader startup SDA values and the verified OSReboot
// callsite/entry from the 2003/09/04 firmware image.
#define SEGABOOT_SDA2 0x81317FA0u
#define SEGABOOT_SDA  0x81317FE0u
#define OSREBOOT_CALLSITE 0x81300384u
#define OSREBOOT_ENTRY    0x81300604u
#define OSREBOOT_STATE_BRANCH 0x8130063Cu
#define OSREBOOT_STATE_BRANCH_EXPECTED 0x418101D4u
#define OSREBOOT_ERROR_PATH 0x81300810u
#define SEGABOOT_DIAG_HANDLER 0x8130EB40u
#define SEGABOOT_DIAG_HANDLER_SIZE 28u
#define SEGABOOT_DIAG_FORMAT (SEGABOOT_TRAMPOLINE + 0x40u)

// 128-byte zero-filled trailer padding verified at file/body offset 0xEB20.
// It is inside the loaded SegaBoot trailer, not DOL BSS or framebuffer memory.
#define SEGABOOT_TRAMPOLINE 0x8130EB20u
#define SEGABOOT_TRAMPOLINE_SIZE 128u

static u8 apploader_header[0x20] __attribute__((aligned(32)));
static u32 si_out[32] __attribute__((aligned(32)));
static u32 si_in[32] __attribute__((aligned(32)));

static int baseboard_jvs_transfer(const u8 *frame, u8 frame_length)
{
    u8 *out = (u8 *)si_out;

    memset(si_out, 0, sizeof(si_out));
    memset(si_in, 0, sizeof(si_in));

    out[0] = 0x70;
    out[1] = (u8)(2 + frame_length);
    out[2] = 0x40;
    out[3] = frame_length;
    memcpy(out + 4, frame, frame_length);

    for (int attempt = 0; attempt < 120; ++attempt)
    {
        if (SI_Transfer(SI_CHAN0, si_out, 128, si_in, 128, NULL, 0))
        {
            SI_Sync();
            return 1;
        }
        SI_Sync();
        VIDEO_WaitVSync();
    }

    return 0;
}

static int unescape_jvs(const u8 *src, unsigned src_length, u8 *dst, unsigned dst_capacity)
{
    unsigned written = 0;

    for (unsigned i = 0; i < src_length; ++i)
    {
        u8 value = src[i];
        if (value == 0xD0)
        {
            if (++i >= src_length)
                return -1;
            value = (u8)(src[i] + 1);
        }

        if (written >= dst_capacity)
            return -1;
        dst[written++] = value;
    }

    return (int)written;
}

static int read_jvs_switches(u8 *system_inputs, u8 *player1_switch0, u8 *player1_switch1)
{
    const u8 frame[] = {0xE0, 0x01, 0x04, 0x20, 0x01, 0x02, 0x28};
    u8 decoded[32];

    if (!baseboard_jvs_transfer(frame, sizeof(frame)))
        return 0;

    const u8 *response = (const u8 *)si_in;
    if (response[0] != 0x01 || response[2] != 0x40 || response[3] < 9)
        return 0;
    if (response[4] != 0xE0)
        return 0;

    const int decoded_length = unescape_jvs(response + 5, response[3] - 1,
                                             decoded, sizeof(decoded));
    if (decoded_length < 8)
        return 0;

    if (decoded[0] != 0x00 || decoded[2] != 0x01 || decoded[3] != 0x01)
        return 0;
    if (decoded[1] + 2 != decoded_length)
        return 0;

    u8 checksum = 0;
    for (int i = 0; i < decoded_length - 1; ++i)
        checksum = (u8)(checksum + decoded[i]);
    if (checksum != decoded[decoded_length - 1])
        return 0;

    *system_inputs = decoded[4];
    *player1_switch0 = decoded[5];
    *player1_switch1 = decoded[6];
    return 1;
}

static u32 read_be32(const u8 *p)
{
    return ((u32)p[0] << 24) | ((u32)p[1] << 16) |
           ((u32)p[2] << 8) | (u32)p[3];
}

static u32 ppc_branch_link(u32 from, u32 to)
{
    const long long displacement = (long long)to - (long long)from;
    if ((displacement & 3) != 0 ||
        displacement < -0x02000000LL || displacement > 0x01FFFFFCLL)
        return 0;

    return 0x48000001u | ((u32)displacement & 0x03FFFFFCu);
}

static int patch_segaboot_osreboot_sda(void)
{
    volatile u32 *const callsite = (volatile u32 *)OSREBOOT_CALLSITE;
    volatile u32 *const state_branch = (volatile u32 *)OSREBOOT_STATE_BRANCH;
    volatile u32 *const error_path = (volatile u32 *)OSREBOOT_ERROR_PATH;
    volatile u32 *const cave = (volatile u32 *)SEGABOOT_TRAMPOLINE;
    const u32 wrapper_address = SEGABOOT_TRAMPOLINE;
    const u32 handler_address = SEGABOOT_DIAG_HANDLER;
    const u32 format_address = SEGABOOT_DIAG_FORMAT;
    static const char diagnostic_format[] = "OSReboot unknown state=%08X\n";

    // Match the exact firmware instructions before changing any code. The
    // state branch remains untouched; only its existing error-path entry is
    // redirected, using an unconditional long-range branch.
    if (*callsite != 0x48000281u ||
        *state_branch != OSREBOOT_STATE_BRANCH_EXPECTED ||
        error_path[0] != 0x387D00DCu ||
        error_path[1] != 0x4CC63182u ||
        error_path[2] != 0x38BD00E8u ||
        error_path[3] != 0x388002B9u ||
        error_path[4] != 0x48003395u)
        return 0;

    // This 128-byte trailer padding block is the same runtime-verified area
    // used by v19, which successfully enters the System Menu. We use only:
    //   EB20..EB33: v19's five-instruction SDA tail-call trampoline
    //   EB40..EB57: six-instruction diagnostic handler
    //   EB60..     : diagnostic format string
    // No zero-run search is performed anywhere else in the loader.
    for (unsigned i = 0; i < SEGABOOT_TRAMPOLINE_SIZE / sizeof(u32); ++i)
        if (cave[i] != 0)
            return 0;

    const u32 wrapper_words[5] = {
        0x3C408131u, // lis r2,0x8131
        0x60427FA0u, // ori r2,r2,0x7fa0
        0x3DA08131u, // lis r13,0x8131
        0x61AD7FE0u, // ori r13,r13,0x7fe0
        0              // b OSREBOOT_ENTRY (filled below; no link)
    };
    u32 wrapper_code[5];
    memcpy(wrapper_code, wrapper_words, sizeof(wrapper_code));
    wrapper_code[4] =
        ppc_branch_link(wrapper_address + 16u, OSREBOOT_ENTRY) & ~1u;

    // OSReboot reaches 0x81300810 only when its state value in r0 exceeds
    // 0x12. Do not derive the diagnostic format pointer from r29: its value
    // is not the code-cave SDA base in this firmware context. Load the
    // verified absolute address 0x8130EB60 directly, report r0, then resume
    // at 0x81300814 so the original UNKNOWN STATE report/fatal path remains.
    const u32 handler_code[7] = {
        0x7C040378u, // mr r4,r0
        0x3C608130u, // lis r3,0x8130
        0x6063EB60u, // ori r3,r3,0xeb60
        0x4CC63182u, // crclr cr1eq
        0,           // bl OSReport at 0x81300444
        0x387D00DCu, // restore original error-message pointer in r3
        0            // b 0x81300814 (continue original error path)
    };
    u32 diagnostic_code[7];
    memcpy(diagnostic_code, handler_code, sizeof(diagnostic_code));
    diagnostic_code[4] =
        ppc_branch_link(handler_address + 16u, 0x81300444u);
    diagnostic_code[6] =
        ppc_branch_link(handler_address + 24u, OSREBOOT_ERROR_PATH + 4u) & ~1u;

    const u32 call_branch = ppc_branch_link(OSREBOOT_CALLSITE, wrapper_address);
    const u32 error_branch =
        ppc_branch_link(OSREBOOT_ERROR_PATH, handler_address) & ~1u;
    if (wrapper_code[4] == 0 || diagnostic_code[3] == 0 ||
        diagnostic_code[5] == 0 || call_branch == 0 || error_branch == 0)
        return 0;

    for (unsigned i = 0; i < 5; ++i)
        cave[i] = wrapper_code[i];
    volatile u32 *const handler = (volatile u32 *)handler_address;
    for (unsigned i = 0; i < 6; ++i)
        handler[i] = diagnostic_code[i];
    memcpy((void *)format_address, diagnostic_format, sizeof(diagnostic_format));

    *callsite = call_branch;
    *error_path = error_branch;

    DCFlushRange((void *)SEGABOOT_TRAMPOLINE, SEGABOOT_TRAMPOLINE_SIZE);
    ICInvalidateRange((void *)SEGABOOT_TRAMPOLINE, SEGABOOT_TRAMPOLINE_SIZE);
    __asm__ volatile("sync\nisync" ::: "memory");
    DCFlushRange((void *)OSREBOOT_CALLSITE, 4);
    ICInvalidateRange((void *)OSREBOOT_CALLSITE, 4);
    DCFlushRange((void *)OSREBOOT_ERROR_PATH, 4);
    ICInvalidateRange((void *)OSREBOOT_ERROR_PATH, 4);
    __asm__ volatile("sync\nisync" ::: "memory");
    return 1;
}

static int triforce_di_read(u32 offset, u32 length, void *buffer,
                            u32 key_a, u32 key_b, u32 key_c, u32 *status_out)
{
    volatile u32 *di = DI_BASE;

    if ((offset & 3u) != 0 || length == 0 || (length & 31u) != 0)
        return 0;

    DCInvalidateRange(buffer, length);
    di[DI_COVER] = di[DI_COVER];

    di[DI_COMMAND_0] = ((TRIFORCE_DI_SEED << 16) | TRIFORCE_DI_READ) ^ key_a;
    di[DI_COMMAND_1] = (offset >> 2) ^ key_b;
    di[DI_COMMAND_2] = length ^ key_c;
    di[DI_DMA_ADDRESS] = (u32)buffer;
    di[DI_DMA_LENGTH] = length;

    __asm__ volatile("sync" ::: "memory");
    di[DI_CONTROL] = 0x7;
    __asm__ volatile("sync" ::: "memory");

    int completed = 0;
    for (int frame = 0; frame < 180; ++frame)
    {
        if ((di[DI_CONTROL] & 1u) == 0)
        {
            completed = 1;
            break;
        }
        VIDEO_WaitVSync();
    }

    if (completed)
    {
        const u32 cover_status = di[DI_COVER];
        di[DI_COVER] = cover_status;
        __asm__ volatile("sync" ::: "memory");
    }

    DCInvalidateRange(buffer, length);
    if (status_out != NULL)
        *status_out = di[DI_STATUS];
    return completed;
}

static void enter_triforce_system_menu(void)
{
    const u32 key_a = *(volatile u32 *)0x80000000;
    const u32 key_b = *(volatile u32 *)0x80000004;
    const u32 key_c = *(volatile u32 *)0x80000008;

    printf("\x1b[22;0HPreparing GC-AM firmware hand-off...");
    VIDEO_Flush();

    memset((void *)0x811FFF00, 0, 0x100);
    *TRIFORCE_RESET_FLAG = 1;
    *SAVE_REGION_START = 0x811FFF00;
    *SAVE_REGION_END = 0x81200000;
    *(volatile u8 *)0x800030E2 = 1;
    DCFlushRange((void *)0x811FFF00, 0x100);
    DCFlushRange((void *)0x812FDFEC, 8);
    DCFlushRange((void *)0x800030E0, 32);
    __asm__ volatile("sync" ::: "memory");

    memset(apploader_header, 0xA5, sizeof(apploader_header));
    u32 header_status = 0;
    if (!triforce_di_read(APploader_HEADER_OFFSET, sizeof(apploader_header),
                          apploader_header, key_a, key_b, key_c, &header_status))
    {
        printf("\x1b[22;0HGC-AM header read failed (DI status %08X)", header_status);
        while (1) VIDEO_WaitVSync();
    }

    const u32 code_size = read_be32(apploader_header + 0x14);
    const u32 trailer_size = read_be32(apploader_header + 0x18);
    const u32 body_offset = APploader_HEADER_OFFSET + 0x20 + code_size;
    const u32 body_length = (trailer_size + 31u) & ~31u;

    printf("\x1b[22;0HSegaBoot app: code %08X trailer %08X", code_size, trailer_size);
    VIDEO_Flush();

    if (trailer_size == 0 || body_length > APploader_MAX_BODY ||
        body_offset < APploader_HEADER_OFFSET || body_offset + body_length < body_offset)
    {
        printf("\x1b[22;0HInvalid SegaBoot apploader bounds");
        while (1) VIDEO_WaitVSync();
    }

    u32 body_status = 0;
    void *const apploader_body = (void *)APploader_BODY_ADDRESS;
    if (!triforce_di_read(body_offset, body_length, apploader_body,
                          key_a, key_b, key_c, &body_status))
    {
        printf("\x1b[22;0HGC-AM app read failed (DI status %08X)", body_status);
        while (1) VIDEO_WaitVSync();
    }

    // Install the SDA tail-call stub in verified zero padding within the
    // just-loaded SegaBoot trailer. This avoids DOL BSS, which v17 showed can
    // fault during the OSReboot/apploader transition.
    if (!patch_segaboot_osreboot_sda())
    {
        printf("\x1b[22;0HOSReboot trailer trampoline install failed");
        while (1) VIDEO_WaitVSync();
    }

    DCFlushRange(apploader_body, body_length);
    ICInvalidateRange(apploader_body, body_length);
    __asm__ volatile("sync\nisync" ::: "memory");

    typedef void (*ApploaderEntry)(void);
    ((ApploaderEntry)APploader_BODY_ADDRESS)();

    printf("\x1b[22;0HSegaBoot apploader returned unexpectedly");
    while (1) VIDEO_WaitVSync();
}

int main(int argc, char **argv)
{
    (void)argc;
    (void)argv;

    VIDEO_Init();
    rmode = VIDEO_GetPreferredMode(NULL);
    if (rmode == NULL)
        while (1) { }

    xfb = MEM_K0_TO_K1(SYS_AllocateFramebuffer(rmode));
    if (xfb == NULL)
        while (1) { }

    console_init(xfb, 20, 20, rmode->fbWidth, rmode->xfbHeight,
                 rmode->fbWidth * VI_DISPLAY_PIX_SZ);

    VIDEO_Configure(rmode);
    VIDEO_SetNextFramebuffer(xfb);
    VIDEO_SetBlack(FALSE);
    VIDEO_Flush();
    VIDEO_WaitVSync();
    if (rmode->viTVMode & VI_NON_INTERLACE)
        VIDEO_WaitVSync();

    printf("\x1b[2J");
    printf("\x1b[2;0HTRIFORCE TEST -> SYSTEM MENU v24");
    printf("\x1b[3;0H--------------------------------------");
    printf("\x1b[5;0Hv24 logs OSReboot state via a fixed, verified trailer handler.");
    printf("\x1b[6;0HNo generic SYS_ResetSystem call is used.");
    printf("\x1b[8;0HInitializing JVS node address...");

    const u8 set_address_frame[] = {0xE0, 0xFF, 0x03, 0xF1, 0x01, 0xF4};
    const int address_sent = baseboard_jvs_transfer(set_address_frame,
                                                    sizeof(set_address_frame));
    const u8 switch_frame[] = {0xE0, 0x01, 0x04, 0x20, 0x01, 0x02, 0x28};
    baseboard_jvs_transfer(switch_frame, sizeof(switch_frame));
    baseboard_jvs_transfer(switch_frame, sizeof(switch_frame));

    printf("\x1b[8;0HSetAddress transfer: %s", address_sent ? "sent" : "FAILED");
    printf("\x1b[10;0HPress the mapped Triforce TEST button.");
    printf("\x1b[11;0HEXPECTED: GC-AM reboot -> SegaBoot SYSTEM MENU.");
    printf("\x1b[13;0HJVS TEST input: system byte bit 0x80.");

    u8 system_inputs = 0;
    u8 player1_switch0 = 0;
    u8 player1_switch1 = 0;

    while (1)
    {
        const int valid = read_jvs_switches(&system_inputs,
                                            &player1_switch0,
                                            &player1_switch1);
        printf("\x1b[15;0HJVS SwitchInput: %-12s", valid ? "PASS" : "WAIT/NO DATA");
        printf("\x1b[17;0HSYSTEM INPUT: 0x%02X   TEST: %s",
               system_inputs, (system_inputs & JVS_TEST_BIT) ? "PRESSED" : "released");
        printf("\x1b[18;0HP1 SWITCH 0: 0x%02X", player1_switch0);
        printf("\x1b[19;0HP1 SWITCH 1: 0x%02X", player1_switch1);

        if (valid && (system_inputs & JVS_TEST_BIT))
        {
            printf("\x1b[21;0HTEST DETECTED - LOADING SEGABOOT...");
            VIDEO_Flush();
            enter_triforce_system_menu();
        }

        VIDEO_WaitVSync();
    }

    return 0;
}