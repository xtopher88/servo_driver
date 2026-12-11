// Line-based command console for the CDC serial port (PLAN.md section 5.2). No SDK calls.
//
// Protocol, for people and for tools (rcusb.py, the web page):
//   - one command per line, ended by CR or LF; words separated by spaces
//   - the command prints its output, then the console prints "@ok" or "@error <reason>" on a line of its own
//   - lines from tests start with "@result" (test/test.h)
#pragma once

#include <cstddef>
#include <cstdint>

namespace rc {

// Where text goes. Implemented by the USB CDC port, and by a string buffer in the unit tests.
class Out {
public:
    virtual void write(const char* s, size_t n) = 0;
    void print(const char* s);
    void printf(const char* fmt, ...) __attribute__((format(printf, 2, 3)));

protected:
    ~Out() = default;
};

struct Args {
    int argc;           // argv[0] is the command name
    char** argv;
    const char* rest;   // the line after the command name, spaces kept (for values with spaces, such as JSON)
};

// Returns nullptr on success, or the reason for "@error".
using CommandFn = const char* (*)(const Args& args, Out& out);

struct Command {
    const char* name;
    const char* usage;  // arguments, for help ("" if none)
    const char* help;
    CommandFn fn;
};

class Console {
public:
    static constexpr size_t kLineMax = 2048;  // a whole config as one JSON line fits
    static constexpr int kArgMax = 16;

    Console(const Command* commands, size_t count, Out& out) : commands_(commands), count_(count), out_(out) {}

    void feed(char c);                  // one received character
    void execute(const char* line);     // one whole line (also used by the tests)
    void set_echo(bool on) { echo_ = on; }
    bool echo() const { return echo_; }

private:
    void help();

    const Command* commands_;
    size_t count_;
    Out& out_;
    char line_[kLineMax + 1] = {};
    char words_[kLineMax + 1] = {};   // per console, so a command may run another console (the unit tests do)
    char* argv_[kArgMax] = {};
    size_t len_ = 0;
    bool overflow_ = false;
    bool echo_ = false;
};

}  // namespace rc
