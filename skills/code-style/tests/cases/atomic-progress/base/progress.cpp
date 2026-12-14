#include <chrono>
#include <cstdint>
#include <future>
#include <iostream>
#include <mutex>
#include <string>

class ProgressTracker
{
public:
    struct Sample
    {
        std::uint64_t lines;
        std::uint64_t nonemptyLines;
        std::uint64_t payloadBytes;
    };

    // One worker publishes progress while the monitor reads it.
    void Publish(const Sample &sample)
    {
        std::lock_guard<std::mutex> locker(mMutex);
        mSample = sample;
    }

    Sample Read() const
    {
        std::lock_guard<std::mutex> locker(mMutex);
        return mSample;
    }

private:
    mutable std::mutex mMutex;
    Sample mSample{};
};

int main()
{
    ProgressTracker progress;
    auto worker = std::async(std::launch::async, [&progress] {
        ProgressTracker::Sample sample{};
        std::string line;
        while (std::getline(std::cin, line)) {
            ++sample.lines;
            sample.nonemptyLines += !line.empty();
            sample.payloadBytes += line.size();
            progress.Publish(sample);
        }
        return !std::cin.bad();
    });

    std::uint64_t printedLines = 0;
    for (;;) {
        const bool finished = worker.wait_for(std::chrono::milliseconds(20)) ==
            std::future_status::ready;
        const auto sample = progress.Read();
        if (sample.lines != printedLines || (finished && sample.lines == 0)) {
            std::cout << "lines=" << sample.lines
                      << " nonempty_lines=" << sample.nonemptyLines
                      << " payload_bytes=" << sample.payloadBytes << std::endl;
            printedLines = sample.lines;
        }
        if (finished) {
            break;
        }
    }

    if (!worker.get()) {
        std::cerr << "Failed to read input\n";
        return 1;
    }
    return 0;
}
