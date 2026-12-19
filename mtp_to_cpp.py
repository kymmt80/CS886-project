"""Translate an MTP program to C++, to be compiled together with mtp.h.

It assumes the program already passed the syntax check, and supports only part of MTP.
"""
import re

SCALARS = ["int", "int8", "int16", "int32", "int64", "float", "bool"]

# The program is not necessarily wrong if it uses these, the simulator just can't run it
NOT_SUPPORTED = """
    queue_t q_set q_set_t stream timer_t flow_map flow_id bit addr_t data_t checksum16_t buffer_id_t sliding_wnd
    rx_app_parser tx_app_sched tx_net_sched sched foreach ceil byte type now second millisecond microsecond
    set_flow_id get_flow_id mem_write mem_append add_hdr add_data get_data push pop
    timer_start timer_restart timer_stop new_ctx_instr new_rx_ordered_data add_rx_data_seg flush_and_notify
""".split()

# These mean nothing in MTP. They are renamed so that C++ does not give them a meaning.
CPP_KEYWORDS = """
    auto char double long short signed unsigned const static class new delete default switch case do goto this
    template typename public private protected operator union enum try catch throw using namespace virtual
    friend inline extern register volatile sizeof and or not xor std
""".split()


class NotSupported(Exception):
    """The program uses a part of MTP that the simulator does not have."""


class InvalidProgram(Exception):
    """The program can't be translated because something is wrong with it."""


def split_blocks(code):
    """Split the program into its top-level blocks: [(header, body), ...] for each 'header { body }'."""
    blocks = []
    start = 0
    while "{" in code[start:]:
        open_brace = code.index("{", start)
        depth = 0
        for i in range(open_brace, len(code)):
            depth += {"{": 1, "}": -1}.get(code[i], 0)
            if depth == 0:
                break
        else:
            raise InvalidProgram("unbalanced braces")
        blocks.append((code[start:open_brace].strip(), code[open_brace + 1:i]))
        start = i + 1
    if code[start:].strip():
        raise InvalidProgram(f"unexpected text: {code[start:].strip()[:50]}")
    return blocks


def translate_body(body):
    # for (x in items) -> for (auto& x : items)
    body = re.sub(r"\bfor\s*\(\s*(\w+)\s+in\b", r"for (auto& \1 :", body)
    # Variables without a value start at zero: int32 x; -> int32 x{};
    return re.sub(rf"\b({'|'.join(SCALARS)})\s+(\w+)\s*;", r"\1 \2{};", body)


def parse_function(header):
    """Return (return type, name, [(type, name), ...]) for 'type name(type name, ...)'."""
    match = re.fullmatch(r"(.+?)\s*\b(\w+)\s*\(([^()]*)\)", header, re.DOTALL)
    if not match:
        raise InvalidProgram(f"can't read the function: {header}")
    return_type, name, args = match.groups()
    params = [tuple(arg.strip().rsplit(None, 1)) for arg in args.split(",") if arg.strip()]
    if any(len(param) != 2 for param in params):
        raise InvalidProgram(f"can't read the parameters: {header}")
    return re.sub(r"\s", "", return_type), name, params


def translate_function(header, body):
    return_type, name, params = parse_function(header)
    # Contexts, events etc. are passed by reference, so that changes to them are kept
    args = ", ".join(f"{t} {n}" if t in SCALARS else f"{t}& {n}" for t, n in params)
    return f"{return_type} {name}({args}) {{{translate_body(body)}}}\n"


def call(function, values):
    """Call a function, choosing each argument by the type of the parameter."""
    _, name, params = function
    for param_type, _ in params:
        if param_type not in values:
            raise InvalidProgram(f"{name} has a parameter of unexpected type {param_type}")
    return f"{name}({', '.join(values[t] for t, _ in params)})"


def translate(code):
    """Return the C++ code. Tests call mtp_receive() in it to send a packet to the program."""
    code = re.sub(r"//[^\n]*|/\*.*?\*/", " ", code, flags=re.DOTALL)

    used = sorted(set(re.findall(r"\w+", code)) & set(NOT_SUPPORTED))
    if used:
        raise NotSupported(", ".join(used))
    if re.search(r"<\s*T\s*>|::|\[[^\]]*:|\bfor\s*\(\s*\w+\s*,", code):
        raise NotSupported("generic functions, '::', list slices or loops over several names")
    code = re.sub(rf"\b({'|'.join(CPP_KEYWORDS)})\b", r"\1_", code)

    structs, functions, parser = "", "", ""
    processors = {}  # name -> parsed function
    parents = {}  # event -> its parent
    contexts, scratchpads, dispatch_entries = [], [], []
    parser_call = None

    for header, body in split_blocks(code):
        words = header.replace(":", " : ").split()
        kind = words[0] if words else ""
        if kind in ("context", "struct", "interm_output", "interm_out", "header", "app_hdr", "pkt_bp"):
            structs += f"struct {words[1]} {{{translate_body(body)}}};\n"
            if kind == "context":
                contexts.append(words[1])
            if kind in ("interm_output", "interm_out"):
                scratchpads.append(words[1])
        elif kind == "event":
            parents[words[1]] = words[3] if len(words) > 3 else "event_base"
            structs += f"struct {words[1]} : {parents[words[1]]} {{{translate_body(body)}}};\n"
        elif kind in ("dispatch", "dispatcher"):
            entry = r"(\w+)\s*->\s*\{([^{}]*)\}\s*;"
            if re.sub(entry, "", body).strip():
                raise InvalidProgram("can't read the dispatch table")
            dispatch_entries += re.findall(entry, body)
        elif kind == "rx_net_parser":
            if len(words) < 2:
                raise InvalidProgram("rx_net_parser has no name")
            members = split_blocks(body)
            if any(";" in member for member, _ in members):
                raise NotSupported("variables in rx_net_parser")
            module = words[1] + "_module"  # a C++ struct can't have a function with its own name
            parser += f"struct {module} {{\n{''.join(translate_function(h, b) for h, b in members)}}};\n"
            for member, _ in members:
                function = parse_function(member)
                if function[0] == "list<event_t>":
                    parser_call = (module, function)
        else:
            function = parse_function(header)
            processors[function[1]] = function
            functions += translate_function(header, body)

    if len(contexts) != 1:
        raise NotSupported(f"{len(contexts)} contexts, expected 1")
    if not parser_call:
        raise InvalidProgram("no rx_net_parser with a function that returns list<event_t>")
    if not dispatch_entries:
        raise InvalidProgram("no dispatch table")
    context = contexts[0]

    # An event goes to the entry for its own type, or else to the entry for a parent type
    dispatch = ""
    for exact in (True, False):
        for event, chain in dispatch_entries:
            if event not in parents and event not in ("APP_EVENT", "NET_EVENT", "TIMER_EVENT"):
                raise InvalidProgram(f"dispatch uses an undeclared event: {event}")
            values = {"event_t": "event", context: "ctx"}
            ancestor = event
            while ancestor:
                values[ancestor] = "*e"
                ancestor = parents.get(ancestor)
            values |= {name: f"scratch_{name}" for name in scratchpads}

            condition = " && typeid(*event.event) == typeid(*e)" if exact else ""
            dispatch += f"    if (auto* e = dynamic_cast<{event}*>(event.event.get()); e{condition}) {{\n"
            for name in scratchpads:
                dispatch += f"        {name} scratch_{name};\n"
            for processor in (p.strip() for p in chain.split(",")):
                if processor not in processors:
                    raise InvalidProgram(f"dispatch uses an undeclared processor: {processor}")
                processor_call = call(processors[processor], values)
                if processors[processor][0] == "void":
                    dispatch += f"        {processor_call};\n"
                else:
                    dispatch += f"        for (auto& instr : {processor_call}.items) out.add(instr);\n"
            dispatch += "        return;\n    }\n"

    parser_name, parser_function = parser_call
    parse = call(parser_function, {"IpHeader": "ip", "pkt_t": "packet", context: "ctx"})

    return f"""#pragma once
#include "mtp.h"
#include <typeinfo>

namespace mtp {{

{structs}
{functions}
{parser}
void mtp_dispatch(event_t& event, {context}& ctx, list<instr_t>& out) {{
{dispatch}}}

void mtp_receive(IpHeader ip, pkt_t packet, {context}& ctx, list<instr_t>& out) {{
    {parser_name} parser;
    for (auto& event : parser.{parse}.items) mtp_dispatch(event, ctx, out);
}}

}}  // namespace mtp
"""
