// SPDX-License-Identifier: GPL-2.0-or-later
#import <AppKit/AppKit.h>
#import "SDL_syswm.h"

void handset_attach_cocoa(SDL_Window *game, SDL_Window *controller)
{
    SDL_SysWMinfo parent, child;
    SDL_VERSION(&parent.version);
    SDL_VERSION(&child.version);
    if (SDL_GetWindowWMInfo(game, &parent) && SDL_GetWindowWMInfo(controller, &child))
        [parent.info.cocoa.window addChildWindow:child.info.cocoa.window ordered:NSWindowAbove];
}
