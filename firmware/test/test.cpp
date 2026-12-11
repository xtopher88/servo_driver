#include "test.h"

#include <cstdio>
#include <cstring>

namespace rc::test {

namespace {
Case* g_first = nullptr;
Case* g_last = nullptr;
bool g_failed = false;
char g_reason[200];

const char* base_name(const char* path) {
    const char* b = path;
    for (const char* p = path; *p; ++p) {
        if (*p == '/' || *p == '\\') b = p + 1;
    }
    return b;
}

// Keeps the first failure of a test; later ones in the same test usually follow from it.
bool first_failure() {
    if (g_failed) return false;
    g_failed = true;
    return true;
}
}  // namespace

Registrar::Registrar(Case* c) {
    // Registration order is link order; keep it so results come out in a stable order.
    if (g_last) {
        g_last->next = c;
    } else {
        g_first = c;
    }
    g_last = c;
}

void fail(const char* file, int line, const char* what) {
    if (first_failure()) snprintf(g_reason, sizeof g_reason, "%s:%d %s", base_name(file), line, what);
}

void fail_eq(const char* file, int line, const char* a, const char* b, long long va, long long vb) {
    if (first_failure()) {
        snprintf(g_reason, sizeof g_reason, "%s:%d %s == %s (%lld != %lld)", base_name(file), line, a, b, va, vb);
    }
}

void fail_str(const char* file, int line, const char* a, const char* va, const char* vb) {
    if (first_failure()) {
        snprintf(g_reason, sizeof g_reason, "%s:%d %s is \"%.60s\", expected \"%.60s\"", base_name(file), line, a,
                 va, vb);
    }
}

Summary run(const char* filter, Out& out) {
    Summary s{0, 0};
    for (Case* c = g_first; c; c = c->next) {
        if (filter && *filter && !strstr(c->name, filter)) continue;
        g_failed = false;
        g_reason[0] = '\0';
        c->fn();
        if (g_failed) {
            ++s.failed;
            out.printf("@result %s fail %s\r\n", c->name, g_reason);
        } else {
            ++s.passed;
            out.printf("@result %s pass\r\n", c->name);
        }
    }
    out.printf("@summary passed=%d failed=%d\r\n", s.passed, s.failed);
    return s;
}

}  // namespace rc::test
