#include <memory>
#include <string>

namespace butil {
class DelegateSimpleThreadPool {
public:
    DelegateSimpleThreadPool(const std::string &name, int workers) {}
    void Start() {}
};
}

struct GzipHandler {
    butil::DelegateSimpleThreadPool *pool;
};

class Executor {
public:
    GzipHandler NewGzipHandler();
private:
    std::unique_ptr<butil::DelegateSimpleThreadPool> mPool;
    int mWorkerCount = 4;
};

GzipHandler Executor::NewGzipHandler()
{
    if (!mPool) {
        mPool = std::make_unique<butil::DelegateSimpleThreadPool>("log-compress", mWorkerCount);
        mPool->Start();
    }
    return GzipHandler{mPool.get()};
}
