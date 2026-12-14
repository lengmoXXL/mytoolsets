#include <memory>
#include <string>
#include <thread>
#include <vector>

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
    void StartWorkers(int count);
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

void Executor::StartWorkers(int count)
{
    std::vector<std::thread> workers;
    workers.reserve(count);
    for (int i = 0; i < count; ++i) {
        workers.emplace_back([this] { NewGzipHandler(); });
    }
    for (auto &worker : workers) {
        worker.join();
    }
}
