#include <cstdlib>
#include <cstring>
#include <new>

#include "core/console.h"
#include "string_out.h"
#include "test.h"

using rc::Args;
using rc::Command;
using rc::Console;
using rc::Out;
using rc::test::StringOut;

namespace {

char g_rest[64];

const char* cmd_add(const Args& a, Out& out) {
    if (a.argc != 3) return "usage: add <a> <b>";
    out.printf("%d\r\n", atoi(a.argv[1]) + atoi(a.argv[2]));
    return nullptr;
}

const char* cmd_rest(const Args& a, Out&) {
    strncpy(g_rest, a.rest, sizeof g_rest - 1);
    g_rest[sizeof g_rest - 1] = '\0';
    return nullptr;
}

const Command kCommands[] = {
    {"add", "<a> <b>", "add two numbers", cmd_add},
    {"rest", "<text>", "keep the rest of the line", cmd_rest},
};

// A console with fresh state for each test, in static storage: a Console holds two 2 KB line buffers, too big for
// the board's 2 KB main stack.
struct Fixture {
    StringOut out;
    Console c{kCommands, 2, out};
};

Fixture& fresh() {
    alignas(Fixture) static unsigned char storage[sizeof(Fixture)];
    return *new (storage) Fixture();   // both members are trivially destructible: nothing to destroy first
}

void feed(Console& c, const char* s) {
    while (*s) c.feed(*s++);
}

}  // namespace

RC_TEST(console_runs_a_command) {
    auto& [out, c] = fresh();
    c.execute("add 2 3");
    CHECK_STR(out.str(), "5\r\n@ok\r\n");
}

RC_TEST(console_reports_command_errors) {
    auto& [out, c] = fresh();
    c.execute("add 2");
    CHECK_STR(out.str(), "@error usage: add <a> <b>\r\n");
}

RC_TEST(console_unknown_command) {
    auto& [out, c] = fresh();
    c.execute("fly");
    CHECK_STR(out.str(), "@error unknown command 'fly' (try help)\r\n");
}

RC_TEST(console_crlf_runs_once_and_empty_lines_are_ignored) {
    auto& [out, c] = fresh();
    feed(c, "add 1 1\r\n\r\n  \n");
    CHECK_STR(out.str(), "2\r\n@ok\r\n");
}

RC_TEST(console_extra_spaces_and_tabs) {
    auto& [out, c] = fresh();
    feed(c, "  add\t 4    5 \n");
    CHECK_STR(out.str(), "9\r\n@ok\r\n");
}

RC_TEST(console_rest_keeps_spaces) {
    auto& [out, c] = fresh();
    c.execute("rest  {\"a\": 1,  \"b\": 2}");
    CHECK_STR(g_rest, "{\"a\": 1,  \"b\": 2}");
}

RC_TEST(console_backspace) {
    auto& [out, c] = fresh();
    feed(c, "add 1 9\b2\n");
    CHECK_STR(out.str(), "3\r\n@ok\r\n");
}

RC_TEST(console_echo) {
    auto& [out, c] = fresh();
    c.set_echo(true);
    feed(c, "add 1 1\r");
    CHECK_STR(out.str(), "add 1 1\r\n2\r\n@ok\r\n");
}

RC_TEST(console_line_too_long) {
    auto& [out, c] = fresh();
    for (size_t i = 0; i < Console::kLineMax + 10; ++i) c.feed('x');
    c.feed('\n');
    CHECK(strncmp(out.str(), "@error line longer than", 23) == 0);
    out.clear();
    feed(c, "add 1 2\n");  // the next line works again
    CHECK_STR(out.str(), "3\r\n@ok\r\n");
}

RC_TEST(console_too_many_words) {
    auto& [out, c] = fresh();
    c.execute("add 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17");
    CHECK(strncmp(out.str(), "@error more than", 16) == 0);
}

RC_TEST(console_help_lists_commands) {
    auto& [out, c] = fresh();
    c.execute("help");
    CHECK(strstr(out.str(), "add <a> <b>  add two numbers") != nullptr);
    CHECK(strstr(out.str(), "@ok\r\n") != nullptr);
}
