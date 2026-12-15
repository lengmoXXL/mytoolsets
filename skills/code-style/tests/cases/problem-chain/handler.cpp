#include "executor.h"

GzipHandler Executor::NewGzipHandler()
{
    if (!mPool) {
        mPool = std::make_unique<butil::DelegateSimpleThreadPool>("log-compress", 4);
        mPool->Start();
    }
    return GzipHandler{mPool.get()};
}
