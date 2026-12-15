#include "executor.h"

Executor::Executor() = default;

Executor::~Executor()
{
    if (mPool) {
        mPool->Stop();
    }
}
