#include <cerrno>
#include <string>
#include <utility>

struct Status {
    int code;
    std::string message;
    Status(int c, std::string m) : code(c), message(std::move(m)) {}
    static Status OK() { return Status(0, ""); }
};

class Logging {
public:
    Status Init(const std::string &path);
private:
    bool mBackends = false;
};

Status Logging::Init(const std::string &path)
{
    if (mBackends) {
        if (path.empty()) {
            return Status::OK();
        }
        return Status(EALREADY, "Logging system already initialized");
    }
    mBackends = true;
    return Status::OK();
}
