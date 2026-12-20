// JOTOFix: use the Oracle logo decoded from the local Director archive by
// the Rust launcher. No proprietary bitmap or palette is embedded in the player.
#if SDL_VERSION_ATLEAST(3, 0, 0)
#include "common/fs.h"
#include "common/ptr.h"
#include "common/stream.h"

namespace {
static bool setupJotoOriginalIcon(SDL_Window *window) {
    if (!window)
        return false;
    // The launcher sets the working directory to the portable game root.
    const Common::FSNode file(Common::Path("state/oracle-icon.rgba"));
    if (!file.exists() || file.isDirectory())
        return false;
    Common::ScopedPtr<Common::SeekableReadStream> stream(file.createReadStream());
    const uint32 size = 80;
    const uint32 rowBytes = size * 4;
    if (!stream || stream->size() != (int64)(size * rowBytes))
        return false;
    SDL_Surface *surface = SDL_CreateSurface(size, size, SDL_PIXELFORMAT_RGBA32);
    if (!surface)
        return false;
    for (uint32 y = 0; y < size; ++y) {
        byte *row = (byte *)surface->pixels + y * surface->pitch;
        if (stream->read(row, rowBytes) != rowBytes) {
            SDL_DestroySurface(surface);
            return false;
        }
    }
    const bool success = SDL_SetWindowIcon(window, surface);
    printf("window_icon=%s source=cipher/shared.dxr cast=1000 size=%dx%d\n",
           success ? "oracle" : "unavailable", surface->w, surface->h);
    SDL_DestroySurface(surface);
    return success;
}
} // namespace
#endif
