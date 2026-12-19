// MTP types and built-ins for the simulator. Programs translated by mtp_to_cpp.py include this file.
#pragma once
#include <any>
#include <concepts>
#include <cstdint>
#include <memory>
#include <stdexcept>
#include <type_traits>
#include <vector>

namespace mtp {

using int8 = int8_t;
using int16 = int16_t;
using int32 = int32_t;
using int64 = int64_t;

template <typename A, typename B>
auto min(A a, B b) { return a < b ? a : b; }
template <typename A, typename B>
auto max(A a, B b) { return a > b ? a : b; }
template <typename A>
auto abs(A a) { return a < 0 ? -a : a; }

template <typename T>
struct list {
    std::vector<T> items;

    void add(T item) { items.push_back(item); }
    void remove() {
        if (items.empty()) throw std::runtime_error("remove() on an empty list");
        items.erase(items.begin());
    }
    int32 len() { return items.size(); }
    T& operator[](int32 i) { return items.at(i); }
    auto begin() { return items.begin(); }
    auto end() { return items.end(); }
};

// Events
struct event_base { virtual ~event_base() = default; };
struct APP_EVENT : event_base {};
struct NET_EVENT : event_base {};
struct TIMER_EVENT : event_base {};

// Holds an event of any type
struct event_t {
    std::shared_ptr<event_base> event;

    event_t() = default;
    template <typename T> requires std::derived_from<T, event_base>
    event_t(const T& e) : event(std::make_shared<T>(e)) {}
};

// A received packet
struct pkt_t {
    std::any contents;

    template <typename T>
    void extract_hdr(T& blueprint) { blueprint = std::any_cast<T>(contents); }
};

// Instructions are only recorded, so that the tests can check them
struct instr_t {
    int32 local_ip = 0;
    int32 remote_ip = 0;
    std::any packet;
};

template <typename T>
instr_t pkt_gen_instr(int32 local_ip, int32 remote_ip, const T& blueprint) {
    return {local_ip, remote_ip, blueprint};
}

// new_pkt() gives an empty packet: every field is 0 or false. It can be assigned to any packet type,
// as in "TcpPacket pkt = new_pkt();". (Our reading: the grammar has new_pkt(), the documentation does not explain it.)
struct new_pkt_t {
    template <typename T>
    operator T() const { return T(); }
};
inline new_pkt_t new_pkt() { return {}; }

}  // namespace mtp
