#pragma once

#include <memory>
#include <string>

namespace butil {
class DelegateSimpleThreadPool {
public:
    DelegateSimpleThreadPool(const std::string &name, int workers) {}
    void Start() {}
    void Stop() {}
};
}

struct GzipHandler {
    butil::DelegateSimpleThreadPool *pool;
};

class Executor {
public:
    Executor();
    ~Executor();
    GzipHandler NewGzipHandler();
private:
    std::unique_ptr<butil::DelegateSimpleThreadPool> mPool;
};
