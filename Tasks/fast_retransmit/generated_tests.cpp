// Runs the generated tests (generated_tests.h). Never include this file in a prompt.
// Unlike tests.cpp, the values are checked after every packet.
// Test ID: <starting context>-<number of repeated ACKs first>-<kinds of the packets under test>
// Usage: ./tests         prints the test IDs
//        ./tests ID      runs one test
#include "program.h"  // the translated MTP program

#include <iostream>
#include <string>
#include <vector>

using namespace mtp;

const int32 LOCAL_IP = 1, REMOTE_IP = 2;

TcpContext start(int32 snd_nxt, int32 ssthresh) {
    TcpContext ctx;
    ctx.local_ip = LOCAL_IP;
    ctx.remote_ip = REMOTE_IP;
    ctx.smss = 1000;
    ctx.cwnd = 10000;
    ctx.ssthresh = ssthresh;
    ctx.snd_una = 1000;
    ctx.snd_nxt = snd_nxt;
    ctx.rwnd = 50000;
    return ctx;
}

TcpPacket ack(int32 ack_no, int32 rwnd, int32 data_len, bool syn, bool fin) {
    TcpPacket pkt;
    pkt.ack_no = ack_no;
    pkt.rwnd = rwnd;
    pkt.data_len = data_len;
    pkt.syn = syn;
    pkt.fin = fin;
    return pkt;
}

struct Step {
    TcpPacket packet;
    // Expected values after this packet. dup_acks and in_fast_recovery are not checked.
    int32 cwnd, ssthresh, snd_una;
    std::vector<int32> sent;  // seq of each packet sent in reaction, all with data_len = smss
};

struct Test {
    std::string id;
    TcpContext ctx;
    std::vector<Step> steps;
};

#include "generated_tests.h"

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
        for (size_t i = 0; i < test.steps.size(); i++) {
            const Step& step = test.steps[i];
            list<instr_t> out;
            mtp_receive({REMOTE_IP, LOCAL_IP}, {step.packet}, ctx, out);

            std::vector<std::string> sent, expected_sent;
            for (auto& instr : out) {
                auto pkt = std::any_cast<TcpPacket>(instr.packet);
                sent.push_back(describe_packet(instr.local_ip, instr.remote_ip, pkt.seq, pkt.data_len));
            }
            for (int32 seq : step.sent) expected_sent.push_back(describe_packet(LOCAL_IP, REMOTE_IP, seq, test.ctx.smss));

            std::string expected = describe(step.cwnd, step.ssthresh, step.snd_una, expected_sent);
            std::string actual = describe(ctx.cwnd, ctx.ssthresh, ctx.snd_una, sent);
            if (actual == expected) continue;
            std::cout << "after packet " << i + 1 << " of " << test.steps.size() << ": expected " << expected
                      << "\n         got      " << actual << "\n";
            return 1;
        }
        return 0;
    }
}
