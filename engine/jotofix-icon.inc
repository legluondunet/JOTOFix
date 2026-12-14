// JOTOFix: use original icon resources locally, without executing the original EXE.
// Included in the SDL window implementation, only for the SDL3 backend.
#if SDL_VERSION_ATLEAST(3, 0, 0)
#include "common/array.h"
#include "common/endian.h"
#include "common/formats/winexe.h"
#include "common/fs.h"
#include "common/ptr.h"
#include "common/stream.h"

namespace {

// Windows NE icons use DIB pixels followed by a 1-bit AND transparency mask.
// Support both the classic 12-byte core header and uncompressed info headers.
static SDL_Surface *decodeJotoIcon(Common::SeekableReadStream &stream) {
    const int64 size = stream.size();
    if (size < 12 || size > 4 * 1024 * 1024)
        return nullptr;
    Common::Array<byte> bytes;
    bytes.resize((uint32)size);
    if (stream.read(&bytes[0], (uint32)size) != (uint32)size)
        return nullptr;
    const byte *data = &bytes[0];
    const uint32 header = READ_LE_UINT32(data);
    uint32 width, doubleHeight, planes, depth, colors = 0;
    uint32 paletteStride;
    if (header == 12) {
        width = READ_LE_UINT16(data + 4);
        doubleHeight = READ_LE_UINT16(data + 6);
        planes = READ_LE_UINT16(data + 8);
        depth = READ_LE_UINT16(data + 10);
        paletteStride = 3;
    } else if ((header == 40 || header == 108 || header == 124) && header <= (uint32)size) {
        width = READ_LE_UINT32(data + 4);
        doubleHeight = READ_LE_UINT32(data + 8);
        planes = READ_LE_UINT16(data + 12);
        depth = READ_LE_UINT16(data + 14);
        if (READ_LE_UINT32(data + 16) != 0)
            return nullptr;
        colors = READ_LE_UINT32(data + 32);
        paletteStride = 4;
    } else {
        return nullptr;
    }
    if (!width || width > 256 || !doubleHeight || doubleHeight > 512 ||
        doubleHeight % 2 || planes != 1 ||
        (depth != 1 && depth != 4 && depth != 8 && depth != 24 && depth != 32))
        return nullptr;
    const uint32 height = doubleHeight / 2;
    if (depth <= 8) {
        const uint32 maxColors = 1U << depth;
        if (!colors)
            colors = maxColors;
        if (colors > maxColors)
            return nullptr;
    } else {
        if (colors > 256)
            return nullptr;
    }
    const uint32 xorPitch = ((width * depth + 31) / 32) * 4;
    const uint32 andPitch = ((width + 31) / 32) * 4;
    const uint32 xorStart = header + colors * paletteStride;
    const uint32 andStart = xorStart + xorPitch * height;
    if (andStart + andPitch * height > (uint32)size)
        return nullptr;
    bool useAlpha = false;
    if (depth == 32)
        for (uint32 y = 0; y < height; ++y)
            for (uint32 x = 0; x < width; ++x)
                if (data[xorStart + y * xorPitch + x * 4 + 3])
                    useAlpha = true;
    SDL_Surface *surface = SDL_CreateSurface(width, height, SDL_PIXELFORMAT_RGBA32);
    if (!surface)
        return nullptr;
    for (uint32 y = 0; y < height; ++y) {
        const uint32 sourceY = height - 1 - y;
        const byte *row = data + xorStart + sourceY * xorPitch;
        const byte *mask = data + andStart + sourceY * andPitch;
        byte *dest = (byte *)surface->pixels + y * surface->pitch;
        for (uint32 x = 0; x < width; ++x) {
            uint32 index = 0;
            const byte *bgr;
            if (depth <= 8) {
                if (depth == 1)
                    index = (row[x / 8] >> (7 - x % 8)) & 1;
                else if (depth == 4)
                    index = (row[x / 2] >> ((x % 2) ? 0 : 4)) & 15;
                else
                    index = row[x];
                if (index >= colors) {
                    SDL_DestroySurface(surface);
                    return nullptr;
                }
                bgr = data + header + index * paletteStride;
            } else {
                bgr = row + x * (depth / 8);
            }
            dest[x * 4] = bgr[2];
            dest[x * 4 + 1] = bgr[1];
            dest[x * 4 + 2] = bgr[0];
            dest[x * 4 + 3] = (mask[x / 8] & (0x80 >> (x % 8))) ? 0 :
                (useAlpha ? bgr[3] : 255);
        }
    }
    return surface;
}

static void considerJotoIcon(Common::WinResources &exe, const Common::WinResourceID &id,
                             SDL_Surface *&best, Common::WinResourceID &bestId) {
    Common::ScopedPtr<Common::SeekableReadStream> stream(exe.getResource(Common::kWinIcon, id));
    if (!stream)
        return;
    SDL_Surface *candidate = decodeJotoIcon(*stream);
    if (!candidate)
        return;
    if (!best || candidate->w * candidate->h > best->w * best->h) {
        if (best)
            SDL_DestroySurface(best);
        best = candidate;
        bestId = id;
    } else {
        SDL_DestroySurface(candidate);
    }
}

static bool setupJotoOriginalIcon(SDL_Window *window) {
    if (!window)
        return false;
    // The launcher verifies game/ and sets the working directory to its root.
    Common::FSNode file(Common::Path("game/jewels.exe"));
    if (!file.exists() && ConfMan.hasKey("path"))
        file = Common::FSNode(ConfMan.getPath("path").join(Common::Path("jewels.exe")));
    if (!file.exists() || file.isDirectory())
        return false;
    Common::ScopedPtr<Common::SeekableReadStream> stream(file.createReadStream());
    if (!stream)
        return false;
    Common::ScopedPtr<Common::WinResources> exe(Common::WinResources::createFromEXE(stream.get()));
    if (!exe)
        return false;

    SDL_Surface *best = nullptr;
    Common::WinResourceID bestId;
    // Prefer the first valid icon group (normally the application icon).
    // If there are only individual icon resources, use the largest valid one.
    for (const auto &groupId : exe->getIDList(Common::kWinGroupIcon)) {
        Common::ScopedPtr<Common::SeekableReadStream> group(exe->getResource(Common::kWinGroupIcon, groupId));
        if (!group || group->size() < 6)
            continue;
        if (group->readUint16LE() != 0 || group->readUint16LE() != 1)
            continue;
        const uint32 count = group->readUint16LE();
        if (!count || count > 256 || group->size() < (int64)(6 + count * 14))
            continue;
        for (uint32 i = 0; i < count; ++i) {
            group->skip(12);
            const uint32 iconId = group->readUint16LE();
            considerJotoIcon(*exe, Common::WinResourceID(iconId), best, bestId);
        }
        if (best)
            break;
    }
    if (!best)
        for (const auto &id : exe->getIDList(Common::kWinIcon))
            considerJotoIcon(*exe, id, best, bestId);
    if (!best) {
        printf("window_icon=original_unavailable\n");
        return false;
    }
    const bool success = SDL_SetWindowIcon(window, best);
    printf("window_icon=%s source=jewels.exe resource=%s size=%dx%d\n",
           success ? "original" : "fallback", bestId.toString().c_str(), best->w, best->h);
    SDL_DestroySurface(best);
    return success;
}

} // namespace
#endif
