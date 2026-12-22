// SPDX-License-Identifier: GPL-2.0-or-later
// Compiled into the SDL2 desktop emulator. Coordinates use a 220 x 426 face.
#include "handset.h"
#include "stic/stic_timings.h"
#ifdef __linux__
#include "SDL_syswm.h"
#endif
#ifdef __APPLE__
extern void handset_attach_cocoa(SDL_Window *, SDL_Window *);
#endif
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>

static SDL_Window *game, *handset;
static SDL_Renderer *canvas;
static SDL_Texture *face;
static int pressed = -1;
static int sector = -1;
static int dragging;
enum { DISC = 16, FACE_WIDTH = 220, FACE_HEIGHT = 426, DISC_X = 104, DISC_Y = 342 };

unsigned handset_buttons;
unsigned handset_direction;
// Contact bits each emulated controller currently reports, from any source
// (USB controller, keyboard or this handset). Both controllers count equally.
static unsigned seen[2], shown;

// Keypad and action contact closures from the Intellivision controller matrix.
// The two upper side buttons are electrically identical.
static const unsigned contacts[] = {
    0x81, 0x41, 0x21, 0x82, 0x42, 0x22, 0x84, 0x44, 0x24,
    0x88, 0x48, 0x28, 0xa0, 0x60, 0xa0, 0xc0
};

static unsigned pending_click;

static int is_attack(unsigned bits)
{
    return bits == contacts[1] || bits == contacts[3] ||
           bits == contacts[5] || bits == contacts[7];
}

// CONT.KEY requires three matching samples. Count emulated cycles from
// the first read so a slow window redraw cannot consume a brief click.
static unsigned stretch_attack(int side, unsigned bits, Uint64 cycles)
{
    static unsigned key[2];
    static Uint64 started[2];
    if (side == 1 && pending_click) {
        if (!bits) bits = pending_click;
        pending_click = 0;
    }
    if (bits != key[side]) {
        if (!bits && key[side] && cycles - started[side] < 6 * NTSC_FRAMCLKS)
            return key[side];
        key[side] = is_attack(bits) ? bits : 0;
        started[side] = cycles;
    }
    return bits;
}

static SDL_Rect key_rect(int i)
{
    if (i < 12)
        return (SDL_Rect){39 + (i % 3) * 44, 67 + (i / 3) * 44, 42, 41};
    return (SDL_Rect){i < 14 ? 2 : 197, i % 2 ? 182 : 122, 21, 52};
}

static void mark(SDL_Rect box)
{
    SDL_SetRenderDrawColor(canvas, 70, 220, 100, 110);
    SDL_RenderFillRect(canvas, &box);
    SDL_SetRenderDrawColor(canvas, 150, 255, 160, 255);
    SDL_RenderDrawRect(canvas, &box);
    const SDL_Rect inner = {box.x + 1, box.y + 1, box.w - 2, box.h - 2};
    SDL_RenderDrawRect(canvas, &inner);
}

// Show what the game reads: the keypad key, side buttons and disc edges.
static void draw_detected(void)
{
    const unsigned v = shown & 0xFF;
    if (!v) return;
    const unsigned high = v & 0xE0;
    const int columns = !!(high & 0x80) + !!(high & 0x40) + !!(high & 0x20);
    if (columns == 1) {
        // One keypad column plus its row: a keypad key.
        for (int i = 0; i < 12; ++i)
            if (contacts[i] == v) { mark(key_rect(i)); return; }
    } else if (columns >= 2) {
        if (high == 0xa0 || high == 0xe0) { mark(key_rect(12)); mark(key_rect(14)); }
        if (high == 0x60 || high == 0xe0) mark(key_rect(13));
        if (high == 0xc0 || high == 0xe0) mark(key_rect(15));
    }
    // Disc bits: 0 down, 1 right, 2 up, 3 left, 4 in-between direction.
    if (v & 0x04) mark((SDL_Rect){DISC_X - 11, DISC_Y - 52, 22, 15});
    if (v & 0x01) mark((SDL_Rect){DISC_X - 11, DISC_Y + 37, 22, 15});
    if (v & 0x08) mark((SDL_Rect){DISC_X - 52, DISC_Y - 11, 15, 22});
    if (v & 0x02) mark((SDL_Rect){DISC_X + 37, DISC_Y - 11, 15, 22});
    if (v & 0x10) mark((SDL_Rect){DISC_X - 5, DISC_Y - 5, 10, 10});
}

static void draw_handset(void)
{
    if (!canvas) return;
    int width, height;
    SDL_GetRendererOutputSize(canvas, &width, &height);
    SDL_RenderSetScale(canvas, (float)width / FACE_WIDTH, (float)height / FACE_HEIGHT);
    SDL_SetRenderDrawColor(canvas, 34, 29, 26, 255);
    SDL_RenderClear(canvas);

    // Sample the four corners of the photographed face to display it head-on.
    const SDL_Color white = {255,255,255,255};
    const SDL_Vertex corners[] = {
        {{15,0},white,{268.f/470,42.f/448}}, {{205,0},white,{418.f/470,98.f/448}},
        {{205,426},white,{204.f/470,388.f/448}}, {{15,426},white,{48.f/470,325.f/448}}
    };
    const int triangles[] = {0,1,2,0,2,3};
    SDL_RenderGeometry(canvas, face, corners, 4, triangles, 6);
    for (int i = 12; i < 16; ++i) {
        SDL_Rect button = key_rect(i);
        SDL_SetRenderDrawColor(canvas, 66, 54, 47, 255);
        SDL_RenderFillRect(canvas, &button);
        SDL_SetRenderDrawColor(canvas, 117, 101, 85, 255);
        SDL_RenderDrawRect(canvas, &button);
        for (int y = button.y + 6; y < button.y + button.h - 4; y += 5)
            SDL_RenderDrawLine(canvas, button.x + 4, y, button.x + button.w - 5, y);
    }
    draw_detected();
    if (pressed >= 0 && pressed != DISC) {
        SDL_Rect hit = key_rect(pressed);
        SDL_SetRenderDrawColor(canvas, 238, 179, 77, 120);
        SDL_RenderFillRect(canvas, &hit);
        SDL_SetRenderDrawColor(canvas, 255, 211, 131, 255);
        SDL_RenderDrawRect(canvas, &hit);
    } else if (sector >= 0) {
        const double angle = sector * (3.141592653589793 / 8);
        const int x = DISC_X + (int)(43 * cos(angle)), y = DISC_Y - (int)(43 * sin(angle));
        SDL_SetRenderDrawColor(canvas, 60, 44, 24, 215);
        for (int dy = -5; dy <= 5; ++dy) {
            const int dx = (int)sqrt(25 - dy * dy);
            SDL_RenderDrawLine(canvas, x-dx, y+dy, x+dx, y+dy);
        }
    }
    SDL_RenderPresent(canvas);
}

static void select_contact(int next, int direction)
{
    if (pressed == next && sector == direction) return;
    pressed = next;
    sector = direction;
    handset_buttons = next >= 0 && next < DISC ? contacts[next] : 0;
    // A mouse down and up can arrive between two reads of the left pad.
    if (is_attack(handset_buttons)) pending_click = handset_buttons;
    handset_direction = 0;
    if (direction >= 0) {
        // jzIntv merges the eight compass bits and their adjacent pairs.
        handset_direction = 1u << (direction / 2);
        if (direction % 2) handset_direction |= 1u << ((direction / 2 + 1) % 8);
    }
    draw_handset();
}

static void pointer_at(int x, int y)
{
    int width, height;
    SDL_GetWindowSize(handset, &width, &height);
    if (width <= 0 || height <= 0) return;
    x = x * FACE_WIDTH / width;
    y = y * FACE_HEIGHT / height;
    const SDL_Point point = {x, y};
    for (int i = 0; i < DISC; ++i) {
        SDL_Rect key = key_rect(i);
        if (SDL_PointInRect(&point, &key)) {
            select_contact(i, -1);
            return;
        }
    }
    const int dx = x - DISC_X, dy = DISC_Y - y;
    const int radius2 = dx * dx + dy * dy;
    if (radius2 >= 36 && radius2 <= 56 * 56) {
        const int angle = (int)lround(atan2(dy, dx) * (8 / 3.141592653589793));
        select_contact(DISC, (angle + 16) % 16);
    } else select_contact(-1, -1);
}

static void release_pointer(void)
{
    if (dragging) SDL_CaptureMouse(SDL_FALSE);
    dragging = 0;
    select_contact(-1, -1);
}

static void dock_handset(void)
{
    if (!handset) return;
    const Uint32 flags = SDL_GetWindowFlags(game);
    if (flags & (SDL_WINDOW_FULLSCREEN | SDL_WINDOW_MINIMIZED | SDL_WINDOW_HIDDEN)) {
        release_pointer();
        SDL_HideWindow(handset);
        return;
    }
    int x, y, w, h, top=0, left=0, bottom=0, right=0;
    SDL_GetWindowPosition(game, &x, &y);
    SDL_GetWindowSize(game, &w, &h);
    SDL_GetWindowBordersSize(game, &top, &left, &bottom, &right);
    int height = h + top + bottom;
    int width = height * FACE_WIDTH / FACE_HEIGHT;
    SDL_Rect area;
    if (SDL_GetDisplayUsableBounds(SDL_GetWindowDisplayIndex(game), &area) == 0) {
        const int room = area.w - (w + left + right);
        if (room > 0 && room < width) {
            width = room;
            height = width * FACE_HEIGHT / FACE_WIDTH;
        }
        if (room >= width && x + w + right + width > area.x + area.w) {
            x = area.x + area.w - w - right - width;
            SDL_SetWindowPosition(game, x, y);
        }
    }
    int oldw, oldh;
    SDL_GetWindowSize(handset, &oldw, &oldh);
    if (oldw != width || oldh != height) SDL_SetWindowSize(handset, width, height);
    SDL_SetWindowPosition(handset, x + w + right, y - top);
    if (SDL_GetWindowFlags(handset) & SDL_WINDOW_HIDDEN) SDL_ShowWindow(handset);
}

// jzIntv draws into a fixed framebuffer. Fit that framebuffer, including its
// border, inside a freely resized game window with its original aspect ratio.
void handset_fit_game(SDL_Renderer *renderer, SDL_Rect *dest, int base_w, int base_h)
{
    if (!handset || SDL_GetWindowFlags(game) & SDL_WINDOW_FULLSCREEN) return;
    int w, h;
    if (SDL_GetRendererOutputSize(renderer, &w, &h)) return;
    const double scale = fmin((double)w / base_w, (double)h / base_h);
    dest->x = (int)((w - base_w * scale) / 2 + dest->x * scale);
    dest->y = (int)((h - base_h * scale) / 2 + dest->y * scale);
    dest->w = (int)(dest->w * scale);
    dest->h = (int)(dest->h * scale);
}

void handset_close(void)
{
    release_pointer();
    if (face) SDL_DestroyTexture(face);
    if (canvas) SDL_DestroyRenderer(canvas);
    if (handset) SDL_DestroyWindow(handset);
    game = handset = NULL;
    canvas = NULL;
    face = NULL;
}

void handset_open(SDL_Window *parent)
{
    const char *image = getenv("PARALELLIA_HANDSET_IMAGE");
    if (!image || !*image) return;
    SDL_Surface *surface = SDL_LoadBMP(image);
    if (!surface) goto error;
    game = parent;
    const char *profile = getenv("PARALELLIA_HANDSET_PROFILE");
    char title[128];
    SDL_snprintf(title, sizeof(title), "Intellivision Controller - %s", profile ? profile : "default");
    handset = SDL_CreateWindow(title, SDL_WINDOWPOS_UNDEFINED, SDL_WINDOWPOS_UNDEFINED,
        220, 426, SDL_WINDOW_HIDDEN | SDL_WINDOW_BORDERLESS | SDL_WINDOW_SKIP_TASKBAR);
    if (handset) canvas = SDL_CreateRenderer(handset, -1, SDL_RENDERER_SOFTWARE);
    if (canvas) face = SDL_CreateTextureFromSurface(canvas, surface);
    SDL_FreeSurface(surface);
    if (!face) goto error;
    SDL_SetTextureScaleMode(face, SDL_ScaleModeLinear);
    SDL_SetHint(SDL_HINT_MOUSE_FOCUS_CLICKTHROUGH, "1");
    SDL_SetWindowResizable(game, SDL_TRUE);
    SDL_SetRenderDrawBlendMode(canvas, SDL_BLENDMODE_BLEND);
#ifdef __linux__
    SDL_SysWMinfo main_info, pad_info;
    SDL_VERSION(&main_info.version);
    SDL_VERSION(&pad_info.version);
    if (SDL_GetWindowWMInfo(parent, &main_info) && SDL_GetWindowWMInfo(handset, &pad_info) &&
        pad_info.subsystem == SDL_SYSWM_X11) {
        XSetTransientForHint(pad_info.info.x11.display, pad_info.info.x11.window,
                             main_info.info.x11.window);
    }
#endif
#ifdef __APPLE__
    handset_attach_cocoa(parent, handset);
#endif
    dock_handset();
    draw_handset();
    SDL_RaiseWindow(game);
    return;
error:
    SDL_Log("Could not open Intellivision controller: %s", SDL_GetError());
    handset_close();
}

unsigned handset_input(int side, unsigned bits, Uint64 cycles)
{
    bits = stretch_attack(side, bits, cycles);
    if (seen[side] == bits) return bits;
    seen[side] = bits;
    const unsigned now = seen[0] | seen[1];
    if (now != shown) {
        shown = now;
        draw_handset();
    }
    return bits;
}

// Name raw USB controller inputs in the terminal and in the input log file
// (PARALELLIA_INPUT_LOG), to check a key map.
static void input_log(const char *format, ...)
{
    static FILE *file;
    static int opened;
    char line[160];
    va_list args;
    va_start(args, format);
    SDL_vsnprintf(line, sizeof(line), format, args);
    va_end(args);
    fputs(line, stderr);
    if (!opened) {
        opened = 1;
        const char *path = getenv("PARALELLIA_INPUT_LOG");
        if (path && *path) file = fopen(path, "w");
    }
    if (file) {
        fputs(line, file);
        fflush(file);
    }
}

static void log_joystick(const SDL_Event *ev)
{
    static int started;
    if (!started) {
        started = 1;
        input_log("Paralellia controller log: each USB controller input is listed below.\n");
    }
    if (ev->type == SDL_JOYDEVICEADDED) {
        SDL_Joystick *stick = SDL_JoystickFromInstanceID(ev->jdevice.which);
        if (!stick) stick = SDL_JoystickOpen(ev->jdevice.which);
        if (stick)
            input_log("USB controller %d: \"%s\", %d axes, %d hats, %d buttons\n",
                      (int)SDL_JoystickInstanceID(stick), SDL_JoystickName(stick),
                      SDL_JoystickNumAxes(stick), SDL_JoystickNumHats(stick),
                      SDL_JoystickNumButtons(stick));
        if (stick) {
            // The resting state the emulator calibrates the disc from.
            char line[120];
            int used = SDL_snprintf(line, sizeof(line), "  at rest: axes");
            for (int a = 0; a < SDL_JoystickNumAxes(stick) && a < 8 && used < 100; a++)
                used += SDL_snprintf(line + used, sizeof(line) - used, " %d", SDL_JoystickGetAxis(stick, a));
            for (int h = 0; h < SDL_JoystickNumHats(stick) && h < 2 && used < 110; h++)
                used += SDL_snprintf(line + used, sizeof(line) - used, " hat %d", SDL_JoystickGetHat(stick, h));
            input_log("%s\n", line);
            used = SDL_snprintf(line, sizeof(line), "  buttons held at start:");
            for (int b = 0; b < SDL_JoystickNumButtons(stick) && b < 32 && used < 110; b++)
                if (SDL_JoystickGetButton(stick, b))
                    used += SDL_snprintf(line + used, sizeof(line) - used, " %d", b);
            input_log("%s\n", line);
        }
    } else if (ev->type == SDL_JOYBUTTONDOWN)
        input_log("USB controller %d: button %d\n", (int)ev->jbutton.which, ev->jbutton.button);
    else if (ev->type == SDL_JOYBUTTONUP)
        input_log("USB controller %d: button %d up\n", (int)ev->jbutton.which, ev->jbutton.button);
    else if (ev->type == SDL_JOYHATMOTION && !ev->jhat.value)
        input_log("USB controller %d: hat %d centered\n", (int)ev->jhat.which, ev->jhat.hat);
    else if (ev->type == SDL_JOYHATMOTION && ev->jhat.value)
        input_log("USB controller %d: hat %d value %d\n", (int)ev->jhat.which, ev->jhat.hat, ev->jhat.value);
    else if (ev->type == SDL_JOYAXISMOTION && ev->jaxis.which >= 0 && ev->jaxis.which < 8 && ev->jaxis.axis < 8) {
        // Every move of 4000 or more, so small or offset swings show too.
        static int logged[8][8];
        int *last = &logged[ev->jaxis.which][ev->jaxis.axis];
        if (abs(ev->jaxis.value - *last) >= 4000) {
            input_log("USB controller %d: axis %d = %d\n", (int)ev->jaxis.which, ev->jaxis.axis, ev->jaxis.value);
            *last = ev->jaxis.value;
        }
    }
}

// Return true when this event belongs only to the companion.
int handset_event(SDL_Event *ev)
{
    log_joystick(ev);
    if (!handset) return 0;
    const Uint32 id = SDL_GetWindowID(handset);
    if (ev->type == SDL_WINDOWEVENT) {
        if (ev->window.windowID == SDL_GetWindowID(game)) {
            switch (ev->window.event) {
                case SDL_WINDOWEVENT_CLOSE: ev->type = SDL_QUIT; break;
                case SDL_WINDOWEVENT_MOVED: case SDL_WINDOWEVENT_SIZE_CHANGED:
                case SDL_WINDOWEVENT_MINIMIZED: case SDL_WINDOWEVENT_RESTORED:
                case SDL_WINDOWEVENT_SHOWN: case SDL_WINDOWEVENT_HIDDEN:
                    dock_handset(); break;
            }
        } else if (ev->window.windowID == id) {
            switch (ev->window.event) {
                case SDL_WINDOWEVENT_EXPOSED: case SDL_WINDOWEVENT_SIZE_CHANGED: draw_handset(); break;
                case SDL_WINDOWEVENT_FOCUS_LOST: release_pointer(); break;
                case SDL_WINDOWEVENT_CLOSE: release_pointer(); SDL_HideWindow(handset); break;
            }
            return 1;
        }
    } else if ((ev->type == SDL_MOUSEBUTTONDOWN || ev->type == SDL_MOUSEBUTTONUP) &&
               ev->button.windowID == id) {
        if (ev->button.button == SDL_BUTTON_LEFT) {
            if (ev->type == SDL_MOUSEBUTTONUP) release_pointer();
            else {
                dragging = 1;
                SDL_CaptureMouse(SDL_TRUE);
                pointer_at(ev->button.x, ev->button.y);
            }
        }
        return 1;
    } else if (ev->type == SDL_MOUSEMOTION && ev->motion.windowID == id) {
        if (dragging) pointer_at(ev->motion.x, ev->motion.y);
        return 1;
    }
    return 0;
}
