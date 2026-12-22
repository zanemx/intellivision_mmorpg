/* Test-only SDL2 bridge. Inject ordinary keyboard events and copy rendered
 * pixels. No access to cartridge, CPU, input mappings or game memory. */
#include <SDL.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <unistd.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

struct display {
    volatile uint32_t version, width, height, heartbeat;
    unsigned char rgb[1024*768*3];
};
static struct display *screen;
static int pad;
static void connect_pad(void) {
    char path[4096];
    snprintf(path, sizeof path, "%s/frame", getenv("QA_PAD"));
    int fd = open(path, O_RDWR|O_CREAT, 0600);
    if (fd < 0 || ftruncate(fd, sizeof *screen)) abort();
    screen = mmap(NULL, sizeof *screen, PROT_READ|PROT_WRITE, MAP_SHARED, fd, 0);
    close(fd);
    if (screen == MAP_FAILED) abort();
    /* A previous process might have stopped midway through a frame. */
    screen->version = screen->width = screen->height = screen->heartbeat = 0;
    snprintf(path, sizeof path, "%s/pad", getenv("QA_PAD"));
    pad = open(path, O_RDWR|O_NONBLOCK);
    if (pad < 0) abort();
}
int SDL_PollEvent(SDL_Event *event) {
    static int (*poll_event)(SDL_Event *);
    if (!poll_event) poll_event = dlsym(RTLD_NEXT, "SDL_PollEvent");
    if (!screen) connect_pad();
    screen->heartbeat++;
    unsigned char key;
    if (event && read(pad, &key, 1) == 1) {
        SDL_zero(*event);
        event->type = key == 0 ? SDL_QUIT : (key & 128 ? SDL_KEYUP : SDL_KEYDOWN);
        event->key.state = key & 128 ? SDL_RELEASED : SDL_PRESSED;
        event->key.keysym.scancode = key & 127;
        event->key.keysym.sym = SDL_GetKeyFromScancode(key & 127);
        return 1;
    }
    return poll_event(event);
}
void SDL_RenderPresent(SDL_Renderer *renderer) {
    static void (*present)(SDL_Renderer *);
    if (!present) present = dlsym(RTLD_NEXT, "SDL_RenderPresent");
    if (!screen) connect_pad();
    int w, h;
    if (!SDL_GetRendererOutputSize(renderer, &w, &h) && w > 0 && h > 0 &&
        w <= 1024 && h <= 768) {
        screen->version++;
        screen->width = w;
        screen->height = h;
        if (SDL_RenderReadPixels(renderer, NULL, SDL_PIXELFORMAT_RGB24, screen->rgb, 3*w))
            abort();
        screen->version++;
    }
    present(renderer);
}
