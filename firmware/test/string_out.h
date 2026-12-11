// An Out that collects text, for tests.
#pragma once

#include <cstring>

#include "core/console.h"

namespace rc::test {

class StringOut final : public Out {
public:
    void write(const char* s, size_t n) override {
        size_t room = sizeof buf_ - 1 - len_;
        if (n > room) n = room;
        memcpy(buf_ + len_, s, n);
        len_ += n;
        buf_[len_] = '\0';
    }
    const char* str() const { return buf_; }
    void clear() {
        len_ = 0;
        buf_[0] = '\0';
    }

private:
    char buf_[1024] = {};
    size_t len_ = 0;
};

}  // namespace rc::test
