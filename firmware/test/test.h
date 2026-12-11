// Minimal unit-test framework, the same on the board (`test` command) and on a PC (test/host_main.cpp).
// No SDK calls, no exceptions, no heap.
//
//   RC_TEST(name) { CHECK(x == 1); CHECK_EQ(a, b); CHECK_STR(s, "text"); }
//
// Output, one line per test: "@result <name> pass" or "@result <name> fail <file>:<line> <what>", then
// "@summary passed=<n> failed=<n>". tools/rcusb.py reads these lines.
#pragma once

#include "core/console.h"

namespace rc::test {

struct Case {
    const char* name;
    void (*fn)();
    Case* next;
};

struct Registrar {
    explicit Registrar(Case* c);
};

void fail(const char* file, int line, const char* what);
void fail_eq(const char* file, int line, const char* a, const char* b, long long va, long long vb);
void fail_str(const char* file, int line, const char* a, const char* va, const char* vb);

struct Summary {
    int passed;
    int failed;
};

// Runs every test whose name contains `filter` (all if null or empty).
Summary run(const char* filter, Out& out);

}  // namespace rc::test

#define RC_TEST(name)                                                         \
    static void rc_test_##name();                                             \
    static ::rc::test::Case rc_case_##name{#name, rc_test_##name, nullptr};   \
    static ::rc::test::Registrar rc_reg_##name(&rc_case_##name);              \
    static void rc_test_##name()

#define CHECK(cond)                                                           \
    do {                                                                      \
        if (!(cond)) ::rc::test::fail(__FILE__, __LINE__, #cond);             \
    } while (0)

#define CHECK_EQ(a, b)                                                        \
    do {                                                                      \
        const auto rc_a_ = (a);                                               \
        const auto rc_b_ = (b);                                               \
        if (!(rc_a_ == rc_b_))                                                \
            ::rc::test::fail_eq(__FILE__, __LINE__, #a, #b,                   \
                                static_cast<long long>(rc_a_),                \
                                static_cast<long long>(rc_b_));               \
    } while (0)

#define CHECK_STR(a, b)                                                       \
    do {                                                                      \
        const char* rc_a_ = (a);                                              \
        const char* rc_b_ = (b);                                              \
        if (__builtin_strcmp(rc_a_, rc_b_) != 0)                              \
            ::rc::test::fail_str(__FILE__, __LINE__, #a, rc_a_, rc_b_);       \
    } while (0)
