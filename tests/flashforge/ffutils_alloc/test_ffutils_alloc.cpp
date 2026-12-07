// Test-only, fresh-process libcurl allocator admission and original FFUtils guards.
// The five callbacks delegate to the C allocator. No target or curl API is replaced.
#include <atomic>
#include <cerrno>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <memory>
#include <stdexcept>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>
#include <algorithm>
#include <limits>
#include <wx/colour.h>
#include <wx/dc.h>
#include <wx/window.h>
#include <curl/curl.h>
#include <arpa/inet.h>
#include <netinet/in.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>
#include "slic3r/GUI/FFUtils.hpp"

#ifndef __WXGTK__
#error This fixture requires the genuine wxGTK SDK selected by its runner.
#endif

using Slic3r::GUI::FFUtils;
namespace fs = std::filesystem;

namespace {
struct AdmissionFailure : std::runtime_error { using std::runtime_error::runtime_error; };
struct SemanticFailure : std::runtime_error { using std::runtime_error::runtime_error; };
void admit(bool condition, const char *message) { if (!condition) throw AdmissionFailure(message); }
unsigned assertions = 0, cases = 0;
void check(bool condition, const char *expression, unsigned line)
{
    ++assertions;
    if (!condition) throw SemanticFailure(std::to_string(line) + ": " + expression);
}
#define CHECK(expression) check((expression), #expression, __LINE__)

// Callback state has fixed bounds and no allocating containers. A single atomic
// lock serializes both the real C operation and its ledger record. The callbacks
// are noexcept, including when libcurl uses a resolver thread.
enum class Kind { Malloc, Free, Realloc, Strdup, Calloc };
const char *kind_name(Kind value)
{
    switch (value) {
    case Kind::Malloc: return "malloc";
    case Kind::Free: return "free";
    case Kind::Realloc: return "realloc";
    case Kind::Strdup: return "strdup";
    case Kind::Calloc: return "calloc";
    }
    return "invalid";
}
struct Event {
    Kind kind; std::size_t n, size;
    std::uint64_t old_id, new_id;
    bool injected;
    unsigned phase;
};
struct Allocation { void *pointer; std::uint64_t id; };
constexpr std::size_t event_capacity = 65536, allocation_capacity = 8192;
Event events[event_capacity]{};
Allocation allocations[allocation_capacity]{};
std::size_t event_count = 0;
std::uint64_t last_id = 0;
std::atomic_flag callback_lock = ATOMIC_FLAG_INIT;
const char *callback_error = nullptr;
unsigned current_phase = 0;
bool injection_armed = false;
std::size_t failure_event_offset = 0, operation_begin = 0;
Kind failure_kind = Kind::Calloc;
std::size_t failure_n = 0, failure_size = 0;
unsigned injected_failures = 0;
struct Lock {
    Lock() noexcept { while (callback_lock.test_and_set(std::memory_order_acquire)) {} }
    ~Lock() noexcept { callback_lock.clear(std::memory_order_release); }
};
void fault(const char *reason) noexcept { if (!callback_error) callback_error = reason; }
std::uint64_t lookup(void *pointer) noexcept
{
    if (!pointer) return 0;
    for (const auto &item : allocations) if (item.pointer == pointer) return item.id;
    fault("callback received an allocation outside its ledger");
    return 0;
}
void forget(void *pointer) noexcept
{
    if (!pointer) return;
    for (auto &item : allocations) if (item.pointer == pointer) { item = {}; return; }
    fault("callback attempted to release an unknown allocation");
}
std::uint64_t remember(void *pointer) noexcept
{
    if (!pointer) return 0;
    for (const auto &item : allocations)
        if (item.pointer == pointer) { fault("duplicate live allocation pointer"); return item.id; }
    for (auto &item : allocations) if (!item.pointer) {
        item = {pointer, ++last_id}; return item.id;
    }
    fault("callback allocation ledger capacity exceeded");
    return 0;
}
void record(Kind kind, std::size_t n, std::size_t size, std::uint64_t old_id,
            std::uint64_t new_id, bool injected) noexcept
{
    if (event_count == event_capacity) { fault("callback event capacity exceeded"); return; }
    events[event_count++] = {kind, n, size, old_id, new_id, injected, current_phase};
}
bool inject(Kind kind, std::size_t n, std::size_t size) noexcept
{
    if (!injection_armed || event_count - operation_begin != failure_event_offset) return false;
    injection_armed = false;
    if (kind != failure_kind || n != failure_n || size != failure_size) {
        fault("unexpected allocator at selected failure point"); return false;
    }
    ++injected_failures;
    errno = ENOMEM;
    return true;
}
void *callback_malloc(std::size_t size) noexcept
{
    Lock guard;
    const bool failed = inject(Kind::Malloc, 1, size);
    void *pointer = failed ? nullptr : std::malloc(size);
    if (!pointer && !failed && size) fault("unplanned malloc failure");
    record(Kind::Malloc, 1, size, 0, remember(pointer), failed);
    return pointer;
}
void callback_free(void *pointer) noexcept
{
    Lock guard;
    const auto id = lookup(pointer);
    forget(pointer);
    std::free(pointer);
    record(Kind::Free, 0, 0, id, 0, false);
}
void *callback_calloc(std::size_t n, std::size_t size) noexcept
{
    Lock guard;
    const bool failed = inject(Kind::Calloc, n, size);
    void *pointer = failed ? nullptr : std::calloc(n, size);
    if (!pointer && !failed && n && size) fault("unplanned calloc failure");
    record(Kind::Calloc, n, size, 0, remember(pointer), failed);
    return pointer;
}
char *callback_strdup(const char *text) noexcept
{
    Lock guard;
    // curl's strdup callback has the same valid NUL-terminated input contract
    // as C strdup. No caller supplies a fabricated or unterminated buffer.
    const std::size_t size = std::strlen(text) + 1;
    const bool failed = inject(Kind::Strdup, 1, size);
    char *pointer = failed ? nullptr : static_cast<char *>(std::malloc(size));
    if (pointer) std::memcpy(pointer, text, size);
    else if (!failed) fault("unplanned strdup failure");
    record(Kind::Strdup, 1, size, 0, remember(pointer), failed);
    return pointer;
}
void *callback_realloc(void *pointer, std::size_t size) noexcept
{
    Lock guard;
    const auto old_id = lookup(pointer);
    const bool failed = inject(Kind::Realloc, 1, size);
    void *replacement = nullptr;
    if (!failed) {
        // In this explicitly Linux/glibc lane, realloc(p,0) frees p. Record
        // that actual C operation, but reject it as an unsupported profile.
        // Neither a fake positive result nor an ambiguous ledger is accepted.
        if (pointer && !size) fault("zero-size realloc is outside the admitted allocation profile");
        // Remove the old identity before realloc can invalidate its pointer.
        // Restore that same identity only when a nonzero-size request fails.
        Allocation *old_slot = nullptr;
        if (pointer) for (auto &item : allocations) if (item.pointer == pointer) {
            old_slot = &item; item = {}; break;
        }
        replacement = std::realloc(pointer, size);
        if (!replacement && size) {
            if (old_slot) *old_slot = {pointer, old_id};
            fault("unplanned realloc failure");
        }
    }
    const auto new_id = replacement ? remember(replacement) : 0;
    record(Kind::Realloc, 1, size, old_id, new_id, failed);
    return replacement;
}

struct CallbackSnapshot {
    std::vector<Event> observed_events;
    std::vector<std::uint64_t> live;
    std::uint64_t allocation_base;
    bool armed;
    unsigned failures;
    const char *error;
};
// Only callers already holding Lock may use this helper. The vectors use the
// ordinary C++ allocator, which curl_global_init_mem does not replace. Neither
// snapshot helper calls libcurl or recursively acquires the callback lock.
CallbackSnapshot snapshot_locked()
{
    CallbackSnapshot result;
    result.observed_events.assign(events, events + event_count);
    for (const auto &item : allocations) if (item.pointer) result.live.push_back(item.id);
    std::sort(result.live.begin(), result.live.end());
    result.allocation_base = last_id;
    result.armed = injection_armed;
    result.failures = injected_failures;
    result.error = callback_error;
    return result;
}
CallbackSnapshot callback_snapshot()
{
    Lock guard;
    return snapshot_locked();
}
std::vector<std::uint64_t> live_ids() { return callback_snapshot().live; }
struct Phase {
    std::string name;
    std::size_t begin, end;
    std::uint64_t allocation_base;
    std::vector<std::uint64_t> live_before, live_after;
    bool aborted = false;
};
std::vector<Phase> phases;
bool phase_open = false;
void begin_phase(const char *name)
{
    admit(!phase_open, "nested callback phase");
    CallbackSnapshot state;
    {
        Lock guard;
        current_phase = static_cast<unsigned>(phases.size() + 1);
        state = snapshot_locked();
    }
    phases.push_back({name, state.observed_events.size(), state.observed_events.size(), state.allocation_base, state.live, {}});
    phase_open = true;
}
Phase end_phase(bool aborted = false)
{
    admit(phase_open, "no callback phase to close");
    const auto state = callback_snapshot();
    auto &phase = phases.back();
    phase.end = state.observed_events.size();
    phase.live_after = state.live;
    phase.aborted = aborted;
    phase_open = false;
    return phase;
}
void callback_admission(const CallbackSnapshot &state)
{
    if (state.error) throw AdmissionFailure(state.error);
}
void callback_admission() { callback_admission(callback_snapshot()); }
std::vector<Event> relative_events(const std::vector<Phase> &parts, const CallbackSnapshot &state)
{
    admit(!parts.empty(), "empty allocator sequence");
    const auto base = parts.front().allocation_base;
    std::vector<Event> result;
    for (const auto &phase : parts) for (auto i = phase.begin; i < phase.end; ++i) {
        Event event = state.observed_events[i];
        admit(!event.old_id || event.old_id > base, "operation released a preexisting callback allocation");
        admit(!event.new_id || event.new_id > base, "operation reused a preexisting allocation identity");
        if (event.old_id) event.old_id -= base;
        if (event.new_id) event.new_id -= base;
        event.phase = 0;
        result.push_back(event);
    }
    return result;
}
bool same_events(const std::vector<Event> &left, const std::vector<Event> &right)
{
    if (left.size() != right.size()) return false;
    for (std::size_t i = 0; i < left.size(); ++i) {
        const auto &a = left[i], &b = right[i];
        if (a.kind != b.kind || a.n != b.n || a.size != b.size || a.old_id != b.old_id ||
            a.new_id != b.new_id || a.injected != b.injected) return false;
    }
    return true;
}
void arm(const Phase &phase, std::size_t offset, const Event &expected)
{
    callback_admission();
    Lock guard;
    admit(!injection_armed, "allocator failure already armed");
    operation_begin = phase.begin;
    failure_event_offset = offset;
    failure_kind = expected.kind; failure_n = expected.n; failure_size = expected.size;
    injection_armed = true;
}
void disarm() noexcept { Lock guard; injection_armed = false; }
void admitted_operation(const Phase &phase, const std::vector<Event> &expected, unsigned expected_failures)
{
    const auto state = callback_snapshot();
    callback_admission(state);
    admit(!state.armed, "planned allocation failure was never reached");
    admit(same_events(relative_events({phase}, state), expected), "actual libcurl sequence differs from admitted probe sequence");
    admit(phase.live_before == phase.live_after, "operation leaked or replaced a callback-managed allocation");
    admit(state.failures == expected_failures, "unexpected cumulative injected-failure count");
}

void json_string(std::ostream &out, const std::string &text)
{
    out << '"';
    for (const unsigned char c : text) {
        if (c == '"' || c == '\\') out << '\\' << c;
        else if (c < 0x20) {
            const char *hex = "0123456789abcdef";
            out << "\\u00" << hex[c >> 4] << hex[c & 15];
        } else out << c;
    }
    out << '"';
}
void json_ids(std::ostream &out, const std::vector<std::uint64_t> &ids)
{
    out << '[';
    for (std::size_t i = 0; i < ids.size(); ++i) { if (i) out << ','; out << ids[i]; }
    out << ']';
}
fs::path artifacts;
bool artifacts_admitted = false;
std::string curl_version_text;
unsigned curl_version_number = 0;
bool global_initialized = false, global_cleanup_completed = false;
bool http_no_pending_connection = false;
unsigned http_requests = 0;
void write_trace(const std::string &status, const std::string &error)
{
    const auto state = callback_snapshot();
    std::ofstream out(artifacts / "allocation-trace.json", std::ios::binary);
    admit(bool(out), "cannot create allocator trace");
    out << "{\"schema_version\":1,\"suite\":\"ffutils_alloc\",\"status\":";
    json_string(out, status); out << ",\"error\":"; json_string(out, error);
    out << ",\"curl_version\":"; json_string(out, curl_version_text);
    out << ",\"curl_version_number\":" << curl_version_number
        << ",\"wx_initialization\":\"none\",\"callback_error\":";
    json_string(out, state.error ? state.error : "");
    out << ",\"event_capacity\":" << event_capacity << ",\"allocation_capacity\":" << allocation_capacity
        << ",\"injected_failures\":" << state.failures
        << ",\"global_initialized\":" << (global_initialized ? "true" : "false")
        << ",\"global_cleanup_completed\":" << (global_cleanup_completed ? "true" : "false")
        << ",\"http_no_pending_connection\":" << (http_no_pending_connection ? "true" : "false")
        << ",\"http_requests\":" << http_requests << ",\"cases\":" << cases
        << ",\"assertions\":" << assertions << ",\"phases\":[";
    for (std::size_t i = 0; i < phases.size(); ++i) {
        if (i) out << ',';
        const auto &p = phases[i];
        out << "{\"name\":"; json_string(out, p.name);
        out << ",\"begin\":" << p.begin << ",\"end\":" << p.end << ",\"allocation_base\":" << p.allocation_base
            << ",\"aborted\":" << (p.aborted ? "true" : "false") << ",\"live_before\":";
        json_ids(out, p.live_before); out << ",\"live_after\":"; json_ids(out, p.live_after); out << '}';
    }
    out << "],\"events\":[";
    for (std::size_t i = 0; i < state.observed_events.size(); ++i) {
        if (i) out << ',';
        const auto &e = state.observed_events[i];
        out << "{\"kind\":\"" << kind_name(e.kind) << "\",\"n\":" << e.n << ",\"size\":" << e.size
            << ",\"old_id\":" << e.old_id << ",\"new_id\":" << e.new_id
            << ",\"injected\":" << (e.injected ? "true" : "false") << ",\"phase\":" << e.phase << '}';
    }
    out << "]}\n";
    out.flush(); admit(bool(out), "allocator trace write failed");
}

class LoopbackServer {
    int listener = -1;
    std::thread worker;
    std::exception_ptr worker_error;
public:
    std::string url, request;
    const std::string response = "HTTP/1.1 204 No Content\r\nContent-Length: 0\r\nX-Alloc-Probe: restored\r\nConnection: close\r\n\r\n";
    LoopbackServer()
    {
        listener = socket(AF_INET, SOCK_STREAM, 0);
        admit(listener >= 0, "loopback socket failed");
        sockaddr_in address{}; address.sin_family = AF_INET; address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
        if (bind(listener, reinterpret_cast<sockaddr *>(&address), sizeof(address)) != 0 || listen(listener, 2) != 0) {
            close(listener); listener = -1; throw AdmissionFailure("loopback bind/listen failed");
        }
        socklen_t size = sizeof(address);
        if (getsockname(listener, reinterpret_cast<sockaddr *>(&address), &size) != 0) {
            close(listener); listener = -1; throw AdmissionFailure("loopback address lookup failed");
        }
        url = "http://127.0.0.1:" + std::to_string(ntohs(address.sin_port)) + "/allocation-probe";
    }
    ~LoopbackServer() { if (worker.joinable()) worker.join(); if (listener >= 0) close(listener); }
    bool no_pending_connection()
    {
        pollfd item{listener, POLLIN, 0};
        const int value = poll(&item, 1, 0);
        admit(value >= 0, "loopback pending-connection poll failed");
        return value == 0;
    }
    void start()
    {
        worker = std::thread([this] {
            int client = -1;
            try {
                pollfd item{listener, POLLIN, 0};
                admit(poll(&item, 1, 5000) == 1 && (item.revents & POLLIN), "restored HTTP connection did not arrive");
                sockaddr_in peer{}; socklen_t size = sizeof(peer);
                client = accept(listener, reinterpret_cast<sockaddr *>(&peer), &size);
                admit(client >= 0 && peer.sin_family == AF_INET && peer.sin_addr.s_addr == htonl(INADDR_LOOPBACK),
                      "restoration peer was not IPv4 loopback");
                while (request.find("\r\n\r\n") == std::string::npos) {
                    item = {client, POLLIN, 0};
                    admit(poll(&item, 1, 3000) == 1 && (item.revents & POLLIN), "HTTP request read timed out");
                    char buffer[2048];
                    const auto count = recv(client, buffer, sizeof(buffer), 0);
                    admit(count > 0, "HTTP request ended before its header terminator");
                    request.append(buffer, static_cast<std::size_t>(count));
                    admit(request.size() <= 16384, "HTTP request exceeded fixture bound");
                }
                ++http_requests;
                std::size_t sent = 0;
                while (sent < response.size()) {
                    const auto count = send(client, response.data() + sent, response.size() - sent, MSG_NOSIGNAL);
                    admit(count > 0, "HTTP response send failed");
                    sent += static_cast<std::size_t>(count);
                }
                shutdown(client, SHUT_WR);
                close(client); client = -1;
            } catch (...) { if (client >= 0) close(client); worker_error = std::current_exception(); }
        });
    }
    void finish()
    {
        if (worker.joinable()) worker.join();
        std::ofstream(artifacts / "http-request.bin", std::ios::binary) << request;
        std::ofstream(artifacts / "http-response.bin", std::ios::binary) << response;
        if (worker_error) std::rethrow_exception(worker_error);
    }
};

void completed(const char *name, unsigned before)
{
    ++cases;
    std::cout << "CASE " << name << '\n'
              << "CASE_ASSERTIONS " << name << " count=" << assertions - before << " total=" << assertions << '\n';
}

void run_cases()
{
    const std::string encoded = "A%00B%2F", decoded("A\0B/", 4);
    begin_phase("global_init");
    // This is the first ordinary or custom libcurl initializer in this fresh
    // executable. CURLE_OK alone is insufficient: real callback probes follow.
    const auto code = curl_global_init_mem(CURL_GLOBAL_DEFAULT, callback_malloc, callback_free,
                                          callback_realloc, callback_strdup, callback_calloc);
    global_initialized = code == CURLE_OK;
    end_phase();
    admit(global_initialized, "curl_global_init_mem failed");
    callback_admission();
    begin_phase("version_profile");
    const auto *version = curl_version_info(CURLVERSION_NOW);
    admit(version != nullptr, "missing genuine libcurl version information");
    curl_version_text = version->version; curl_version_number = version->version_num;
    end_phase();
    admit(curl_version_number == 0x080500, "only the reviewed libcurl 8.5.0 execution profile is admitted");
    std::cout << "NATIVE_ENV curl=" << curl_version_text << " version_num=" << curl_version_number
              << " wx_sdk=wxGTK wx_initialization=none allocator=curl_global_init_mem\n";

    // Learn the exact real-library sequence disarmed, then require it again in
    // each selected target call. This is an admission witness, not product credit.
    begin_phase("probe_create");
    std::unique_ptr<CURL, decltype(&curl_easy_cleanup)> handle(curl_easy_init(), curl_easy_cleanup);
    const auto create = end_phase();
    admit(handle != nullptr && create.end > create.begin, "custom callbacks were not active for real curl_easy_init");
    const auto create_state = callback_snapshot();
    const auto first = create_state.observed_events[create.begin];
    admit(first.kind == Kind::Calloc && first.n == 1 && first.size > 0 && first.new_id > 0,
          "libcurl handle creation no longer starts with the reviewed calloc");
    begin_phase("probe_decode");
    int length = 0;
    std::unique_ptr<char, decltype(&curl_free)> raw(
        curl_easy_unescape(handle.get(), encoded.c_str(), static_cast<int>(encoded.size()), &length), curl_free);
    const auto decode = end_phase();
    admit(raw != nullptr && length == 4 && std::string(raw.get(), length) == decoded, "real decoder probe failed");
    const auto decode_state = callback_snapshot();
    admit(decode.end == decode.begin + 1 && decode_state.observed_events[decode.begin].kind == Kind::Malloc &&
          decode_state.observed_events[decode.begin].n == 1 && decode_state.observed_events[decode.begin].size == encoded.size() + 1 &&
          decode_state.observed_events[decode.begin].new_id > 0, "decoder did not use the reviewed one-buffer allocation");
    begin_phase("probe_free_decoded");
    raw.reset();
    const auto free_decoded = end_phase();
    begin_phase("probe_cleanup");
    handle.reset();
    const auto cleanup = end_phase();
    const auto probe_state = callback_snapshot();
    callback_admission(probe_state);
    admit(create.live_before == cleanup.live_after, "real disarmed probe did not release its callback allocations");
    const auto successful_decode = relative_events({create, decode, free_decoded, cleanup}, probe_state);
    auto fail_handle = relative_events({create}, probe_state);
    fail_handle.resize(1); fail_handle[0].new_id = 0; fail_handle[0].injected = true;
    auto fail_decode = relative_events({create, decode, cleanup}, probe_state);
    const auto decode_index = create.end - create.begin;
    fail_decode[decode_index].new_id = 0; fail_decode[decode_index].injected = true;

    unsigned before = assertions;
    begin_phase("url_handle_failure"); arm(phases.back(), 0, first);
    const std::string init_failure_result = FFUtils::urlUnescape(encoded);
    admitted_operation(end_phase(), fail_handle, 1);
    CHECK(init_failure_result == encoded);
    begin_phase("url_handle_restored");
    const std::string init_restored_result = FFUtils::urlUnescape(encoded);
    admitted_operation(end_phase(), successful_decode, 1);
    CHECK(init_restored_result == decoded);
    CHECK(init_restored_result.size() == 4);
    completed("url_easy_allocation_failure_and_restoration", before);

    before = assertions;
    begin_phase("url_decode_failure"); arm(phases.back(), decode_index, probe_state.observed_events[decode.begin]);
    const std::string decode_failure_result = FFUtils::urlUnescape(encoded);
    admitted_operation(end_phase(), fail_decode, 2);
    CHECK(decode_failure_result == encoded);
    begin_phase("url_decode_restored");
    const std::string decode_restored_result = FFUtils::urlUnescape(encoded);
    admitted_operation(end_phase(), successful_decode, 2);
    CHECK(decode_restored_result == decoded);
    CHECK(decode_restored_result[1] == '\0');
    completed("url_decode_allocation_failure_and_restoration", before);

    before = assertions;
    LoopbackServer server;
    const std::vector<std::string> keys{"x-alloc-probe"};
    const std::string user_agent = "FFUtilsAllocationFixture/1";
    std::map<std::string, std::string> headers{{"caller-owned", "retained"}};
    const auto original_headers = headers;
    begin_phase("http_handle_failure"); arm(phases.back(), 0, first);
    const long failed_status = FFUtils::getHttpHeaders(server.url, keys, user_agent, headers, 2000);
    admitted_operation(end_phase(), fail_handle, 3);
    http_no_pending_connection = server.no_pending_connection();
    CHECK(failed_status == -1);
    CHECK(headers == original_headers);
    CHECK(http_no_pending_connection);
    server.start();
    begin_phase("http_handle_restored");
    const long restored_status = FFUtils::getHttpHeaders(server.url, keys, user_agent, headers, 2000);
    const auto restored = end_phase();
    server.finish();
    const auto restored_state = callback_snapshot();
    callback_admission(restored_state);
    admit(!restored_state.armed && restored_state.failures == 3 && restored.end > restored.begin &&
          restored.live_before == restored.live_after, "HTTP restoration allocator cleanup failed");
    CHECK(restored_status == 204);
    CHECK(headers.at("x-alloc-probe") == "X-Alloc-Probe: restored\r\n");
    CHECK(headers.at("caller-owned") == "retained");
    CHECK(headers.size() == 2);
    CHECK(http_requests == 1);
    CHECK(server.request.rfind("GET /allocation-probe HTTP/1.1\r\n", 0) == 0);
    CHECK(server.no_pending_connection());
    completed("http_easy_allocation_failure_and_restoration", before);
}
} // namespace

int main(int argc, char **)
{
    int result = 4;
    std::string status = "admission_failure", error;
    try {
        admit(argc == 1, "this fixture accepts no command-line arguments");
        const char *directory = std::getenv("FFUTILS_ALLOC_ARTIFACT_DIR");
        admit(directory && *directory, "missing explicit allocator artifact directory");
        artifacts = fs::path(directory);
        const fs::path expected = fs::canonical("/proc/self/exe").parent_path() / "allocation-transcripts";
        admit(artifacts.is_absolute() && artifacts == expected && fs::canonical(artifacts) == artifacts &&
              fs::is_directory(artifacts) && fs::is_empty(artifacts), "allocator artifact directory is not fresh and binary-owned");
        artifacts_admitted = true;
        run_cases();
        status = "passed"; result = 0;
    } catch (const SemanticFailure &failure) {
        status = "semantic_failure"; error = failure.what(); result = 1;
    } catch (const std::exception &failure) {
        status = "admission_failure"; error = failure.what(); result = 4;
    }
    disarm();
    try {
        if (phase_open) end_phase(true);
        if (global_initialized) {
            begin_phase("global_cleanup"); curl_global_cleanup(); end_phase();
            global_cleanup_completed = true;
            callback_admission();
            admit(live_ids().empty(), "global cleanup retained callback-managed allocations");
        }
        if (artifacts_admitted) write_trace(status, error);
    } catch (const std::exception &failure) {
        status = "admission_failure"; error = failure.what(); result = 4;
        try { if (artifacts_admitted) write_trace(status, error); } catch (...) {}
    }
    if (result == 0) std::cout << "PASS ffutils_alloc cases=" << cases << " assertions=" << assertions << '\n';
    else if (result == 1) std::cout << "FAIL ffutils_alloc: " << error << '\n';
    else std::cout << "HARNESS_ERROR ffutils_alloc: " << error << '\n';
    return result;
}
