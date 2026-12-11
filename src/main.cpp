// JOTOFix - original CD inspection prototype.
#include <archive.h>
#include <archive_entry.h>
#include <algorithm>
#include <cctype>
#include <filesystem>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

#ifdef _WIN32
#include <windows.h>
#endif

namespace fs = std::filesystem;

static std::string lower(std::string value) {
    for (char &c : value)
        c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return value;
}

static fs::path executable_directory() {
#ifdef _WIN32
    std::vector<wchar_t> path(32768);
    const auto n = GetModuleFileNameW(nullptr, path.data(), static_cast<DWORD>(path.size()));
    if (n == 0 || n >= path.size())
        throw std::runtime_error("Cannot determine executable directory");
    return fs::path(std::wstring(path.data(), n)).parent_path();
#else
    return fs::read_symlink("/proc/self/exe").parent_path();
#endif
}

static fs::path find_iso() {
    std::vector<fs::path> images;
    for (const auto &entry : fs::directory_iterator(executable_directory())) {
        if (entry.is_regular_file() && lower(entry.path().extension().string()) == ".iso")
            images.push_back(entry.path());
    }
    if (images.size() != 1)
        throw std::runtime_error("Place exactly one ISO beside JOTOFix or use --inspect-iso PATH");
    return images.front();
}

static std::string archive_error(archive *reader) {
    const char *message = archive_error_string(reader);
    return message ? message : "unknown archive error";
}

static int inspect_iso(const fs::path &path) {
    std::unique_ptr<archive, decltype(&archive_read_free)> reader(archive_read_new(), &archive_read_free);
    if (!reader)
        throw std::runtime_error("Cannot allocate ISO reader");
    if (archive_read_support_format_iso9660(reader.get()) != ARCHIVE_OK)
        throw std::runtime_error(archive_error(reader.get()));
#ifdef _WIN32
    const int opened = archive_read_open_filename_w(reader.get(), path.c_str(), 10240);
#else
    const int opened = archive_read_open_filename(reader.get(), path.c_str(), 10240);
#endif
    if (opened != ARCHIVE_OK)
        throw std::runtime_error(archive_error(reader.get()));
    std::cout << "ISO: " << path.u8string() << '\n';
    unsigned files = 0, dxr = 0, cmv = 0, mov = 0;
    bool jewels = false, navload = false, movieidx = false, catplayr = false;
    archive_entry *entry = nullptr;
    int status;
    while ((status = archive_read_next_header(reader.get(), &entry)) == ARCHIVE_OK) {
        const char *name = archive_entry_pathname(entry);
        if (!name)
            throw std::runtime_error("ISO entry has no pathname");
        if (archive_entry_filetype(entry) == AE_IFREG) {
            ++files;
            std::string relative = lower(name);
            const auto slash = relative.find_last_of('/');
            std::string base = relative.substr(slash == std::string::npos ? 0 : slash + 1);
            const auto version = base.rfind(';');
            if (version != std::string::npos)
                base.resize(version);
            const auto extension = fs::path(base).extension().string();
            dxr += extension == ".dxr";
            cmv += extension == ".cmv";
            mov += extension == ".mov";
            jewels |= base == "jewels.exe" && (slash == std::string::npos || relative.substr(0, slash) == ".");
            navload |= base == "navload.dxr";
            movieidx |= base == "movieidx.dll";
            catplayr |= base == "catplayr.dll";
            std::cout << archive_entry_size(entry) << '\t' << name << '\n';
        }
        if (archive_read_data_skip(reader.get()) != ARCHIVE_OK)
            throw std::runtime_error(archive_error(reader.get()));
    }
    if (status != ARCHIVE_EOF)
        throw std::runtime_error(archive_error(reader.get()));
    std::cout << "\nFiles: " << files << "\nDXR: " << dxr
              << "\nCMV: " << cmv << "\nMOV: " << mov
              << "\nJEWELS.EXE: " << (jewels ? "found" : "missing")
              << "\nNAVLOAD.DXR: " << (navload ? "found" : "missing")
              << "\nMOVIEIDX.DLL: " << (movieidx ? "found" : "missing")
              << "\nCATPLAYR.DLL: " << (catplayr ? "found" : "missing") << '\n';
    const bool candidate = jewels && navload && movieidx && catplayr && cmv > 0;
    std::cout << "Jewels Windows CD candidate: " << (candidate ? "yes" : "no")
              << "\nEdition: unverified\n";
    return candidate ? 0 : 2;
}

int main(int argc, char **argv) {
    try {
        if (argc == 1)
            return inspect_iso(find_iso());
        const std::string command = argv[1];
        if (argc == 2 && command == "--version") {
            std::cout << "JOTOFix 0.1.0 (ISO inspection prototype)\n";
            return 0;
        }
        if (argc == 2 && command == "--help") {
            std::cout << "Usage: JOTOFix [--inspect-iso PATH | --version | --help]\n";
            return 0;
        }
        if (argc == 3 && command == "--inspect-iso")
            return inspect_iso(fs::u8path(argv[2]));
        std::cerr << "Invalid arguments. See --help.\n";
        return 1;
    } catch (const std::exception &error) {
        std::cerr << "JOTOFix: " << error.what() << '\n';
        return 1;
    }
}
