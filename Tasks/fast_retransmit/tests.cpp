// Tests for fast retransmit / fast recovery (RFC 5681 section 3.2). Never include this file in a prompt.
// Usage: ./tests         prints the test IDs
//        ./tests T1      runs one test
#include "program.h"  // the translated MTP program

#include <iostream>
#include <string>
#include <vector>

using namespace mtp;

const int32 LOCAL_IP = 1, REMOTE_IP = 2;

// FlightSize is 8000. It differs from cwnd on purpose, to catch code that halves cwnd.
TcpContext start(int32 snd_nxt = 9000) {
    TcpContext ctx;
    ctx.local_ip = LOCAL_IP;
    ctx.remote_ip = REMOTE_IP;
    ctx.smss = 1000;
    ctx.cwnd = 10000;
    ctx.ssthresh = 64000;
    ctx.snd_una = 1000;
    ctx.snd_nxt = snd_nxt;
    ctx.rwnd = 50000;
    return ctx;
}

TcpPacket ack(int32 ack_no, int32 rwnd = 50000, int32 data_len = 0, bool syn = false, bool fin = false) {
    TcpPacket pkt;
    pkt.ack_no = ack_no;
    pkt.rwnd = rwnd;
    pkt.data_len = data_len;
    pkt.syn = syn;
    pkt.fin = fin;
    return pkt;
}

struct Test {
    std::string id;
    TcpContext ctx;
    std::vector<TcpPacket> packets;
    // Expected values after the last packet. dup_acks and in_fast_recovery are not checked.
    int32 cwnd, ssthresh, snd_una;
    std::vector<int32> sent;  // seq of each packet sent, all with data_len = smss
};

const std::vector<Test> TESTS = {
    // Two duplicates do nothing (step 1)
    {"T1", start(), {ack(1000), ack(1000)}, 10000, 64000, 1000, {}},
    // The third duplicate retransmits (steps 2 and 3)
    {"T2", start(), {ack(1000), ack(1000), ack(1000)}, 7000, 4000, 1000, {1000}},
    // More duplicates inflate cwnd, with no second retransmission (step 4)
    {"T3", start(), {ack(1000), ack(1000), ack(1000), ack(1000), ack(1000)}, 9000, 4000, 1000, {1000}},
    // ssthresh is at least 2*SMSS (equation 4)
    {"T4", start(4000), {ack(1000), ack(1000), ack(1000)}, 5000, 2000, 1000, {1000}},
    // A new ACK ends recovery and deflates cwnd (step 6)
    {"T5", start(), {ack(1000), ack(1000), ack(1000), ack(1000), ack(1000), ack(9000)}, 4000, 4000, 9000, {1000}},
    // A new ACK resets the duplicate count
    {"T6", start(), {ack(1000), ack(1000), ack(2000), ack(2000), ack(2000)}, 10000, 64000, 2000, {}},
    // A second loss is handled after recovery (steps 2, 3 and 6)
    {"T7", start(), {ack(1000), ack(1000), ack(1000), ack(4000), ack(4000), ack(4000), ack(4000)},
     5500, 2500, 4000, {1000, 4000}},
    // ACKs with data, SYN or FIN are not duplicates (section 2, b and c)
    {"T8", start(), {ack(1000), ack(1000), ack(1000, 50000, 100), ack(1000, 50000, 0, true),
                     ack(1000, 50000, 0, false, true)}, 10000, 64000, 1000, {}},
    // An ACK that changes the window is not a duplicate (section 2, e)
    {"T9", start(), {ack(1000), ack(1000), ack(1000, 40000)}, 10000, 64000, 1000, {}},
    // No duplicates without outstanding data (section 2, a)
    {"T10", start(1000), {ack(1000), ack(1000), ack(1000)}, 10000, 64000, 1000, {}},
};

std::string describe(int32 cwnd, int32 ssthresh, int32 snd_una, const std::vector<std::string>& sent) {
    std::string text = "cwnd=" + std::to_string(cwnd) + " ssthresh=" + std::to_string(ssthresh) +
                       " snd_una=" + std::to_string(snd_una) + " sent=[";
    for (auto& s : sent) text += s + " ";
    return text + "]";
}

std::string describe_packet(int32 from, int32 to, int32 seq, int32 data_len) {
    return std::to_string(from) + "->" + std::to_string(to) + ":seq=" + std::to_string(seq) +
           ",len=" + std::to_string(data_len);
}

int main(int argc, char** argv) {
    for (const Test& test : TESTS) {
        if (argc < 2) {
            std::cout << test.id << "\n";
            continue;
        }
        if (test.id != argv[1]) continue;

        TcpContext ctx = test.ctx;
        list<instr_t> out;
        for (const TcpPacket& packet : test.packets) mtp_receive({REMOTE_IP, LOCAL_IP}, {packet}, ctx, out);

        std::vector<std::string> sent, expected_sent;
        for (auto& instr : out) {
            auto pkt = std::any_cast<TcpPacket>(instr.packet);
            sent.push_back(describe_packet(instr.local_ip, instr.remote_ip, pkt.seq, pkt.data_len));
        }
        for (int32 seq : test.sent) expected_sent.push_back(describe_packet(LOCAL_IP, REMOTE_IP, seq, test.ctx.smss));

        std::string expected = describe(test.cwnd, test.ssthresh, test.snd_una, expected_sent);
        std::string actual = describe(ctx.cwnd, ctx.ssthresh, ctx.snd_una, sent);
        if (actual == expected) return 0;
        std::cout << "expected " << expected << "\n         got      " << actual << "\n";
        return 1;
    }
}
