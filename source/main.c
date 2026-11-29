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

// SegaBoot's secondary apploader establishes these small-data pointers at
// startup. Its OSReboot routine uses r2/r13-relative globals and must run
// with this module's SDA even when entered from a thread with another TOC.
#define SEGABOOT_SDA2 0x81317FA0u
#define SEGABOOT_SDA  0x81317FE0u
#define OSREBOOT_CALLSITE 0x81300384u
#define OSREBOOT_ENTRY    0x81300604u
#define OSREBOOT_WRAPPER  0x817FF000u

static u8 apploader_header[0x20] __attribute__((aligned(32)));
static u32 si_out[32] __attribute__((aligned(32)));
static u32 si_in[32] __attribute__((aligned(32)));

static int baseboard_jvs_transfer(const u8 *frame, u8 frame_length)
{
    u8 *out = (u8 *)si_out;

    memset(si_out, 0, sizeof(si_out));
    memset(si_in, 0, sizeof(si_in));

    // GC-AM SI command 0x70; subcommand 0x40 forwards a JVS-IO frame.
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
    volatile u32 *const wrapper = (volatile u32 *)OSREBOOT_WRAPPER;

    // The verified SegaBoot 3.10.2 trailer has a single direct call to
    // OSReboot at 0x81300384 (BL 0x81300604 = 0x48000281).
    if (*callsite != 0x48000281u)
        return 0;

    // Require at least 24 MiB MEM1: the wrapper occupies its final page.
    if (*(volatile u32 *)0x80000028u < 0x01800000u)
        return 0;

    const u32 wrapper_words[16] = {
        0x9421FFF0u, // stwu r1,-16(r1)
        0x7C0802A6u, // mflr r0
        0x90010004u, // stw r0,4(r1)
        0x9041000Cu, // stw r2,12(r1)
        0x91A10008u, // stw r13,8(r1)
        0x3C408131u, // lis r2,0x8131
        0x60427FA0u, // ori r2,r2,0x7fa0
        0x3DA08131u, // lis r13,0x8131
        0x61AD7FE0u, // ori r13,r13,0x7fe0
        0,            // bl OSREBOOT_ENTRY (filled below)
        0x81A10008u, // lwz r13,8(r1)
        0x8041000Cu, // lwz r2,12(r1)
        0x80010004u, // lwz r0,4(r1)
        0x7C0803A6u, // mtlr r0
        0x38210010u, // addi r1,r1,16
        0x4E800020u  // blr
    };

    u32 code[16];
    memcpy(code, wrapper_words, sizeof(code));
    code[9] = ppc_branch_link(OSREBOOT_WRAPPER + 9u * 4u, OSREBOOT_ENTRY);
    const u32 call_branch = ppc_branch_link(OSREBOOT_CALLSITE, OSREBOOT_WRAPPER);
    if (code[9] == 0 || call_branch == 0)
        return 0;

    for (unsigned i = 0; i < 16; ++i)
        wrapper[i] = code[i];

    *callsite = call_branch;

    DCFlushRange((void *)OSREBOOT_WRAPPER, sizeof(code));
    ICInvalidateRange((void *)OSREBOOT_WRAPPER, sizeof(code));
    DCFlushRange((void *)OSREBOOT_CALLSITE, 4);
    ICInvalidateRange((void *)OSREBOOT_CALLSITE, 4);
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

    // This is the same read-only GC-AM command used by the user-tested v08
    // firmware-map probe. Seed 1 is odd and leaves the three decoder keys
    // unchanged between the header read and the secondary-apploader read.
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
        // Match the VS2002 DI completion handler: acknowledge the DI cover/
        // interrupt status at 0xCC006004 after DMA completion. The original
        // async queue does this from its interrupt handler; this probe polls
        // the transfer directly, so it must perform the acknowledgement here.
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

    // Reproduce the wake marker and saved-region metadata published by the
    // known-good VS2002 reset path before its DI read at 0x2440.
    memset((void *)0x811FFF00, 0, 0x100);
    *TRIFORCE_RESET_FLAG = 1;
    *SAVE_REGION_START = 0x811FFF00;
    *SAVE_REGION_END = 0x81200000;
    *(volatile u8 *)0x800030E2 = 1;
    DCFlushRange((void *)0x811FFF00, 0x100);
    DCFlushRange((void *)0x812FDFEC, 8);
    DCFlushRange((void *)0x800030E0, 32);
    __asm__ volatile("sync" ::: "memory");

    // The first read at 0x2440 activates Dolphin's SegaBoot firmware map and
    // retrieves the SegaBoot apploader header.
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

    // VS2002's 0x801CB724 loader reads the aligned trailer from
    // 0x2440 + 0x20 + code_size to 0x81300000, then branches to that code.
    u32 body_status = 0;
    void *const apploader_body = (void *)APploader_BODY_ADDRESS;
    if (!triforce_di_read(body_offset, body_length, apploader_body,
                          key_a, key_b, key_c, &body_status))
    {
        printf("\x1b[22;0HGC-AM app read failed (DI status %08X)", body_status);
        while (1) VIDEO_WaitVSync();
    }

    // v15 diagnostic: the v14 exception context had r2=0x81320F20 and
    // r13=0x81320C40, while SegaBoot's startup sets r2=0x81317FA0 and
    // r13=0x81317FE0. Its OSReboot state is at r13-0x7F58 (0x81310088).
    // Route the one OSReboot call through a wrapper that temporarily restores
    // SegaBoot's SDA2/SDA, then restores the caller's r2/r13 on return.
    if (!patch_segaboot_osreboot_sda())
    {
        printf("\x1b[22;0HOSReboot SDA wrapper install failed");
        while (1) VIDEO_WaitVSync();
    }

    DCFlushRange(apploader_body, body_length);
    ICInvalidateRange(apploader_body, body_length);
    __asm__ volatile("sync\nisync" ::: "memory");

    // The SegaBoot secondary apploader performs the GC-AM OSReboot and
    // returns control through the normal Triforce System Menu boot path.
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
    printf("\x1b[2;0HTRIFORCE TEST -> SYSTEM MENU v15");
    printf("\x1b[3;0H--------------------------------------");
    printf("\x1b[5;0HTEST uses the GC-AM SegaBoot apploader hand-off + OSReboot SDA wrapper.");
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
