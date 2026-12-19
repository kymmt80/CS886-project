"""State machine for fast retransmit / fast recovery (RFC 5681 section 3.2), written by hand from the RFC.

It is the answer key for generated tests. Never include this file in a prompt.
It follows the scope in description.txt. It is not derived from reference.mtp.

States:
    DUP0, DUP1, DUP2   0, 1 or 2 duplicate ACKs counted, not in fast recovery
    RECOVERY           in fast recovery

Packet kinds:
    NEW_ACK     acknowledges new data: ack_no > snd_una
    DUPLICATE   a duplicate ACK: conditions (a)-(e) of RFC 5681 section 2
    OTHER       anything else: old ACK, data, SYN, FIN, changed window, nothing outstanding
"""

START_STATE = "DUP0"

# (state, packet kind) -> (next state, action)
TRANSITIONS = {
    ("DUP0", "DUPLICATE"): ("DUP1", "nothing"),                 # step 1
    ("DUP1", "DUPLICATE"): ("DUP2", "nothing"),                 # step 1
    ("DUP2", "DUPLICATE"): ("RECOVERY", "fast_retransmit"),     # steps 2 and 3
    ("RECOVERY", "DUPLICATE"): ("RECOVERY", "inflate"),         # step 4

    ("DUP0", "NEW_ACK"): ("DUP0", "advance"),
    ("DUP1", "NEW_ACK"): ("DUP0", "advance"),
    ("DUP2", "NEW_ACK"): ("DUP0", "advance"),
    ("RECOVERY", "NEW_ACK"): ("DUP0", "deflate_and_advance"),   # step 6

    ("DUP0", "OTHER"): ("DUP0", "nothing"),
    ("DUP1", "OTHER"): ("DUP1", "nothing"),
    ("DUP2", "OTHER"): ("DUP2", "nothing"),
    ("RECOVERY", "OTHER"): ("RECOVERY", "nothing"),
}


def packet_kind(ctx, pkt):
    if pkt["ack_no"] > ctx["snd_una"]:
        return "NEW_ACK"
    if (ctx["snd_nxt"] > ctx["snd_una"]             # (a) there is outstanding data
            and pkt["data_len"] == 0                # (b) no data
            and not pkt["syn"] and not pkt["fin"]   # (c) SYN and FIN are off
            and pkt["ack_no"] == ctx["snd_una"]     # (d) same acknowledgment number
            and pkt["rwnd"] == ctx["rwnd"]):        # (e) same window as the last packet
        return "DUPLICATE"
    return "OTHER"


def step(state, ctx, pkt):
    """Process one packet. Changes ctx, and returns the next state and the seq of each retransmitted segment."""
    next_state, action = TRANSITIONS[(state, packet_kind(ctx, pkt))]
    sent = []

    if action == "fast_retransmit":
        flight_size = ctx["snd_nxt"] - ctx["snd_una"]
        ctx["ssthresh"] = max(flight_size // 2, 2 * ctx["smss"])   # equation 4
        ctx["cwnd"] = ctx["ssthresh"] + 3 * ctx["smss"]
        sent.append(ctx["snd_una"])
    elif action == "inflate":
        ctx["cwnd"] = ctx["cwnd"] + ctx["smss"]
    elif action == "advance":
        ctx["snd_una"] = pkt["ack_no"]
    elif action == "deflate_and_advance":
        ctx["cwnd"] = ctx["ssthresh"]
        ctx["snd_una"] = pkt["ack_no"]

    ctx["rwnd"] = pkt["rwnd"]   # every packet updates the window
    return next_state, sent
