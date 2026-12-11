#include "core/console.h"

#include <cstdarg>
#include <cstdio>
#include <cstring>

namespace rc {

void Out::print(const char* s) { write(s, strlen(s)); }

void Out::printf(const char* fmt, ...) {
    char buf[256];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(buf, sizeof buf, fmt, ap);
    va_end(ap);
    if (n < 0) return;
    write(buf, static_cast<size_t>(n) < sizeof buf ? static_cast<size_t>(n) : sizeof buf - 1);
}

void Console::feed(char c) {
    if (c == '\r' || c == '\n') {
        if (echo_) out_.print("\r\n");
        if (overflow_) {
            out_.printf("@error line longer than %u characters\r\n", static_cast<unsigned>(kLineMax));
        } else if (len_ > 0) {
            line_[len_] = '\0';
            execute(line_);
        }
        len_ = 0;
        overflow_ = false;
        return;
    }
    if (c == '\b' || c == 0x7f) {  // backspace or delete, for people typing in a terminal
        if (len_ > 0) {
            --len_;
            if (echo_) out_.print("\b \b");
        }
        return;
    }
    if (len_ >= kLineMax) {
        overflow_ = true;
        return;
    }
    line_[len_++] = c;
    if (echo_) out_.write(&c, 1);
}

void Console::execute(const char* line) {
    char* words = words_;
    char** argv = argv_;
    strncpy(words, line, kLineMax);
    words[kLineMax] = '\0';

    int argc = 0;
    const char* rest = "";
    char* p = words;
    while (*p) {
        while (*p == ' ' || *p == '\t') *p++ = '\0';
        if (!*p) break;
        if (argc == kArgMax) {
            out_.printf("@error more than %d words\r\n", kArgMax);
            return;
        }
        argv[argc++] = p;
        while (*p && *p != ' ' && *p != '\t') ++p;
    }
    if (argc == 0) return;

    // The rest of the original line after the command name.
    const char* q = line;
    while (*q == ' ' || *q == '\t') ++q;
    q += strlen(argv[0]);
    while (*q == ' ' || *q == '\t') ++q;
    rest = q;

    if (strcmp(argv[0], "help") == 0) {
        help();
        out_.print("@ok\r\n");
        return;
    }
    for (size_t i = 0; i < count_; ++i) {
        if (strcmp(argv[0], commands_[i].name) == 0) {
            const char* err = commands_[i].fn(Args{argc, argv, rest}, out_);
            if (err) {
                out_.printf("@error %s\r\n", err);
            } else {
                out_.print("@ok\r\n");
            }
            return;
        }
    }
    out_.printf("@error unknown command '%s' (try help)\r\n", argv[0]);
}

void Console::help() {
    out_.print("help  this list\r\n");
    for (size_t i = 0; i < count_; ++i) {
        const Command& c = commands_[i];
        out_.printf("%s%s%s  %s\r\n", c.name, c.usage[0] ? " " : "", c.usage, c.help);
    }
}

}  // namespace rc
