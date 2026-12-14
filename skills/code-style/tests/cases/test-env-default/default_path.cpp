#include <cstdlib>
#include <filesystem>

std::filesystem::path DefaultLogPath()
{
    std::filesystem::path defaultPath = "/var/log/app";
    if (const auto *testDir = std::getenv("TEST_TMPDIR")) {
        defaultPath = std::filesystem::path(testDir) / defaultPath.filename();
    }
    return defaultPath;
}
