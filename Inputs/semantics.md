# Modular Transport Programming (MTP): Semantic Reference

Source: *Modular Transport Programming (MTP), Language Documentation, Version 2.0*, supplied report, Sections 2–3. This reference consolidates the report's language semantics and APIs for use in LLM code-generation and translation prompts. It has not been verified against the current grammar, compiler, or runtime.

## 1. Programming and execution model

MTP is a target-agnostic, event-driven DSL for specifying transport-layer protocols. It is a constrained C-like imperative language organized around event processing chains.

An MTP program specifies how to transform an input event and its relevant flow context(s) into updated context(s) and output instructions. The target implements these instructions. MTP describes protocol behavior rather than low-level implementation details such as packet memory allocation, buffer management, batching, or execution pipelines.

The input events originate from application requests, incoming network packets, or timer expirations. The output instructions describe operations such as data reassembly, packet generation, timer management, context initialization, and target-supported packet scheduling.

The logical event-processing sequence is:

1. Application or network interface parsers generate events from incoming requests or packets. Timer expiration can also generate an event.
2. Events are enqueued in the event scheduler.
3. The dispatcher selects an ordered chain of event processors based on the event type.
4. The target provides the relevant persistent flow context and a temporary scratchpad for processing the event.
5. Event processors read the event, access and update the context, exchange intermediate results, and generate instructions.
6. The target implements the instructions, such as generating outgoing packets, delivering data to the application, or setting timers.

The target is responsible for providing the input/output API, executing event processing chains, and ensuring flow-context state consistency. The report motivates global and shared state in addition to per-flow state, but does not fully specify the API or consistency semantics for such shared state.

*Source: Section 2 and Section 3.12; Figure 1.*

## 2. Events and flow identifiers

Events represent inputs that drive transport protocol behavior. Event types are user-defined and classified under one of three major types:

| Event category | Meaning |
| --- | --- |
| `APP_EVENT` | Originates from an application request. |
| `NET_EVENT` | Originates from a packet received from the network layer. |
| `TIMER_EVENT` | Originates from expiration of a previously created timer. |

An event declaration specifies its name, parent type, and fields. Example from the report:

```text
event EVENT_NAME : APP_EVENT {
    int field1;
    int field2;
    bool field3;
}
```

Events can inherit fields from other event types. Event processors can process subclasses of their declared event type. If an event subclass has no dispatcher entry, the dispatcher uses the superclass's entry, according to Section 3.12.3.

`event_t` is the generic event type, used for example in parser return values of type `list<event_t>`.

Each event implicitly has a `flow_id` identifying its flow. A flow identifier consists of a tuple of user-defined values. For TCP, the report gives source and destination addresses and ports as an example. Flow identifiers can be compared for equality.

| Documented operation | Meaning |
| --- | --- |
| `flow_id myId` | Declare a flow identifier. |
| `myId(T val1, ..., T valN)` | Construct an identifier from a tuple of values (report notation). |
| `myId1 == myId2` | Compare flow identifiers. |
| `get_flow_id(event_t EVENT)` | Get the event's flow identifier. |
| `set_flow_id(event_t EVENT, flow_id id)` | Set the event's flow identifier. |

*Source: Sections 3.1, 3.3.1, 3.8.4, 3.8.7, 3.11.3, 3.12.3–3.12.4.*

## 3. Persistent context and temporary scratchpad

### Context

A `context` declares persistent state associated with a flow. The target provides the relevant context when processing events belonging to that flow. Event processors can read and modify its fields; changes persist across events. Fields can have initial values when the connection is instantiated.

```text
context CONTEXT_NAME {
    int field1;
    bool field3;
    int field4 = 30;
}
```

### Scratchpad

A scratchpad holds intermediate values shared across event processors in the same chain. The target creates one scratchpad instance for processing an event and passes it through the chain. Its temporary contents are lost when the final processor finishes. It is not a substitute for persistent flow context. The report mentions that it commonly contains the flow's context object, without fully specifying the associated reference semantics.

```text
scratchpad SCRATCHPAD_NAME {
    int field1;
    float field2;
    bool field3;
}
```

The report uses `scratchpad` in Sections 3.6 and 3.11.2 but uses `interm_output`/`interm_out` for intermediate values in Sections 3.12.3–3.12.4. The exact current name and processor parameter syntax require verification against the current grammar and compiler.

*Source: Sections 3.4–3.6, 3.11.2, 3.12.3–3.12.5.*

## 4. Dispatcher and event processors

The dispatcher maps event types to one or more event processors. Processors execute in the order in which they are listed; this is a chain rather than an unordered set of handlers. Context and intermediate results are passed between processors.

```text
dispatch table{
    EVENT1 -> {processor1};
    EVENT2 -> {processor2, processor1};
}
```

`EVENT1` is handled by `processor1`. `EVENT2` is handled first by `processor2`, then by `processor1`.

Event processors (EPs) implement the protocol logic. They have constrained function signatures consisting of:

- An incoming event of the appropriate event type.
- The persistent context for the event's flow.
- A scratchpad/intermediate-output object for passing temporary information along the chain.

The documented return types are `list<instr_t>` for generated instructions or `void` when no instructions are returned. A processor can modify the context even when it does not generate output instructions.

Illustrative declaration from Section 3.6 (not a complete implementation):

```text
list<instr_t> sendProcessor(MyEvent ev, MyContext ctx,
    scratchpad s) {
    /*process*/
}
```

Generic processors are described using template-like notation `<T>` so that more than one event type can be handled. Such processors must not access fields absent from the received event type. Section 3.12.4 instead uses `interm_out out` for the third parameter; see the version notes.

*Source: Sections 3.5–3.6, 3.12.3–3.12.4.*

## 5. Application and network interfaces

### Application-to-Transport interface

The Application-to-Transport Interface Module converts application requests into events. The report describes `app_msg_t` as a sequence of bits representing an application request and associated information, including data to send. `request_parser` receives the request and returns a list of events for dispatch. Section 3.12.1 states that an unmatched request generates a default `ERROR_EVENT`.

Documented interface skeleton (ellipsis denotes omitted logic):

```text
application_to_transport att_module {
    list<event_t> request_parser(app_msg_t request) {
        ...
        return event_list;
    }
}
```

Section 3.3.2 leaves application parsing as TBA. The report does not specify the complete methods for accessing application-message fields.

### Network-to-Transport interface

The Network-to-Transport Interface Module parses received packets and their network headers to produce events. Section 3.12.2 names the parser `packet_parser`; Section 3.3.1 uses `net_parser` in an example. Verify the required name and module declaration in the current grammar.

Documented parser signature from Section 3.12.2:

```text
list<event_t> packet_parser(IPBP ipbp, pkt_t packet)
```

`pkt_t` represents a received packet. Its documented `extract(pkt_bp_t bp)` method extracts a packet blueprint and removes that blueprint from the packet instance. A parser may use extracted header values to identify the appropriate event type and set its flow identifier.

The report describes temporary storage of payload data while the event is processed, avoiding unnecessary copying between modules. Data can then be stored for later reassembly and delivery to the application.

*Source: Sections 3.3, 3.8.3–3.8.5, 3.12.1–3.12.2.*

## 6. Packet blueprints and payloads

Packet blueprints describe the structure and metadata of incoming or outgoing packets. MTP does not directly construct packet buffers for transmission; event processors specify blueprints and generate instructions, leaving actual packet creation to the target.

Blueprints specify:

- Header fields in the appropriate order and their values or initial values.
- Payload data or nested packet blueprints, if applicable.
- Segmentation behavior when multiple packets must be generated.
- Computation rules for fields such as checksums or packet lengths, where supported.

Initial values for countable fields (e.g., sequence numbers) can be modified by the target during segmentation. Fields common to packets can be set by the event processor. A control packet may contain only headers and no payload.

`data_t` represents packet payload. `addr_t` represents an address outside MTP, such as target memory. The report describes `seg_data(addr_t addr, int s)` as initializing a `data_t` payload from `s` bytes at `addr`. Payloads may also contain nested blueprints, as when a packet contains multiple frames.

Section 3.8.8 documents another function:

```text
unseg_data(addr_t address, int total_len, int segment_len,
           int header_val, int data_size)
```

It describes segmentation parameters: payload address, total length, segment size, a blueprint header value to modify across segments, and the blueprint data-field size. The returned `data_t` is placed in a blueprint payload field. Verify the current signature and meaning of the two final arguments before use.

The report also describes segmentation rules using `[bp::field, first, mid, last]`, giving the specified field value for the first, intermediate, and last packets respectively. The target handles actual data movement and packet creation. The exact syntax and relationship between these two descriptions of segmentation are not fully established by the report.

The report marks `checksum16_t` as uncertain in the v2.0 built-in type table, and uses `CRC16_t` in its blueprint example. Checksum fields are described as capable of referring to a checksum algorithm and the fields used in its calculation (e.g., `bp.checksum = CRC16(...)`). Do not assume any of these checksum names are currently implemented without verification.

*Source: Sections 3.2, 3.7.2, 3.8.2, 3.8.8–3.8.9, 3.11.4.*

## 7. Output instructions

Event processors generate instructions to specify actions for the target. The following names and signatures are taken from the report; current support must be verified independently.

### 7.1 Receive-side reassembly

| Instruction | Semantic effect |
| --- | --- |
| `new_rx_ordered_data(int size, int unit_id, addr_t addr)` | Establish an ordered data unit identified by `unit_id`. Size may be finite for a message or infinite for a byte stream; the report does not specify how infinity is encoded. Optional `addr` specifies where data should eventually be made available to the application. |
| `add_rx_data_seg(addr_t addr, int len, int uid, int offset)` | Add a segment of `len` bytes located at `addr` to ordered data unit `uid`, at byte offset `offset`. Specifies relative order, not memory layout. |
| `flush_and_notify(int uid, int len, addr_t addr)` | Make `len` consecutive bytes from the first unflushed position of data unit `uid` available to the application at `addr`, advance the unflushed position by `len`, and notify the application. |

The target is responsible for memory allocation and physical reassembly. The report's network-module skeleton uses the shorter names `new_ordered_data` and `add_data_seg`; these conflict with the names above and require verification.

### 7.2 Packet generation

```text
instr_t pkt_gen_instr(int32 local_ip, int32 remote_ip, pkt_bp bp)
```

Constructs an instruction to generate packets according to the blueprint `bp`, from `local_ip` to `remote_ip`. The target constructs and transmits packets according to the blueprint and relevant segmentation/scheduling instructions. The signature uses `pkt_bp` while the built-in type table uses `pkt_bp_t`; verify the current type name.

### 7.3 Timers

Timers are identified by programmer-chosen integer IDs. Expiration enqueues a timer event, which is handled according to the dispatcher and event processing chain.

| Instruction | Semantic effect |
| --- | --- |
| `instr_t timer_start(int tid, int duration)` | Start timer `tid` with the specified duration; the report states seconds. |
| `instr_t timer_restart(int tid, int duration)` | Restart timer `tid` with a new duration; the previous duration is retained if omitted. Does nothing if the timer does not exist, according to the report. |
| `instr_t timer_stop(int tid)` | Stop timer `tid`. |

Verify the current duration unit, timer scope, and expiration-event fields before implementing timeout behavior. The report illustrates a TCP retransmission timer associated with a connection but does not fully specify the timer ID namespace or how a timer ID is mapped to a particular event type.

### 7.4 Context initialization

```text
instr_t new_ctx_instr(context, field1 = ..., field2 = ..., ...)
```

Constructs an instruction to initialize a context for the flow, specifying the context identifier and initial field values. The report uses this operation when establishing a connection; it does not define every detail of context creation and destruction.

### 7.5 Scheduling

MTP delegates actual packet scheduling to the target. Programs cannot directly enforce arbitrary priorities or transmission rates. Targets expose scheduling blocks describing input queues, scheduling policies, and allowed compositions. Each block produces a single output packet stream that may be connected to another block if supported.

The report outlines the following APIs with placeholder parameter types:

- `new_sched_block(? S, ? queue_cnt, ? params...)`: instantiate a scheduling block at compile time. Queue count may be fixed or `PER_FLOW` if supported. Per-flow queues also require the identifying header fields. Additional parameters depend on the queue type.
- At runtime, programs may specify the destination queue for packets generated from a blueprint and, where supported, adjust scheduling parameters (e.g., `set_rate(? flow_id, ? params...)`).

These are conceptual signatures, not verified callable APIs. Scheduling is target-dependent; do not invent a concrete signature or assume support for a specific scheduling policy.

*Source: Sections 3.7.1–3.7.5.*

## 8. Built-in data types and operations

The following types are described in the report's v2.0 type table (Table 4) and related sections. The version labels are from the report, not an assertion about the current implementation.

| Type | Meaning |
| --- | --- |
| `int8`, `int16`, `int32`, `int64` | Integer values. |
| `bool`, `float` | Boolean and floating-point values. |
| `list<T>` | Homogeneous collection of values. Nested lists are disallowed in the report. |
| `pkt_bp_t` | Generic packet blueprint. |
| `pkt_t` | Received network packet. |
| `addr_t` | External memory address. |
| `event_t` | Generic event. |
| `app_msg_t` | Application-layer request and associated information. |
| `bit<int>` | Fixed-width group of bits; restricted to packet blueprints according to Table 4. |
| `flow_id` | Tuple-based flow identifier. |
| `flow_map` | Mapping from flow identifiers to values of a given type; operations unspecified. |
| `data_t` | Packet payload. |
| `window_t` | Sliding window of boolean flags indexed by numbers. |
| `instr_t` | Instruction type, as used in event processor returns and output API signatures. |
| `time_t`, `timer_t` | Marked deprecated in the report's type table. |
| `checksum16_t` | Packet checksum type; marked uncertain in the report's type table. |

### Lists

The report describes `list<T> myList` with no explicit constructor. Operations:

| Operation | Meaning |
| --- | --- |
| `add(T data)` | Add an element. |
| `remove()` | Remove the first element. |
| `[int i]` | Access element at index `i`. |

The report does not specify an operation for list length, empty-list behavior, or index origin.

### Bit fields

Section 3.8.6 gives `bits<size> myBits(int size)` as an example, whereas Table 4 uses `bit<int>` and restricts it to packet blueprints. It describes `bits[i]` for accessing or setting a bit and `get_size()` for retrieving the number of bits. Verify the declaration and operation syntax.

### Sliding windows

`window_t` manages boolean flags over a sequence of numbers. It can represent which positions in a sliding window have been marked, for example in transport protocols using sequence numbers.

| Operation | Meaning |
| --- | --- |
| `new_window_t(int start, int end)` | Create a window from `start` to `end`. |
| `set(int num, int len = 0)` | Set flags for `num` and the following `len` numbers to true. |
| `unset(int num, int len = 0)` | Unset flags for the corresponding range. **Uncertain:** the report says “unsets the flags to true,” which conflicts with the operation name and the description of false/unset flags. Verify the actual behavior. |
| `first_unset()` | Find the first number in the window whose flag is false. |
| `slide(int num, int len)` | Advance the starting number to `num`. If `len` is supplied, the documented span is `[num:num + len]`; otherwise retain the previous length. |

Initial flag values, boundary inclusivity, wraparound, out-of-range behavior, and the treatment of flags when sliding are not fully specified by the report.

### Other constructs

- `struct`: heterogeneous grouping of fields, similar to a C++ struct; the report states that a trailing semicolon is not required.
- Global constants: must be declared at the start of the program, before modules or struct-like constructs; behave similarly to C macros.
- Mathematical functions: `abs()` returns the absolute value of a number. `min(a, b)` and `max(a, b)` return the smaller and the larger of two numbers (from the current grammar, not listed in the report).

*Source: Sections 3.8–3.11; Tables 4–13.*

## 9. Version and verification notes

The supplied document is an older reference relative to the current implementation. Use the accompanying current ANTLR grammar for syntax, and verified current compiler/runtime behavior for semantics and supported APIs when available. Do not treat a syntactically valid program as necessarily semantically correct.

The following items are particularly important to verify before relying on them in generated code:

| Item | Issue in the supplied report |
| --- | --- |
| EP intermediate parameter | `scratchpad`, `interm_output`, and `interm_out` all occur. |
| Network parser | `net_parser` and `packet_parser` both occur. |
| Reassembly API | Full instruction names differ from names used in the network-module skeleton. |
| Packet blueprint type | `pkt_bp` and `pkt_bp_t` both occur. |
| Checksum | `checksum16_t`, `CRC16_t`, and `CRC16(...)` appear; support is marked uncertain. |
| Bit-field type | `bit<int>` and `bits<size>` differ. |
| Integer types | Examples use `int` and `uint16`, while Table 4 lists sized signed-looking integer names only. Actual accepted types and arithmetic semantics require verification. |
| Timer and context APIs | Timer-related types are marked deprecated, but instruction-based timer operations are described. Scope, units, and lifecycle details need checking. |
| Sliding window | `unset` description contradicts its name; initialization, boundaries and wraparound are unspecified. |
| Segmentation and scheduling | Multiple segmentation forms and incomplete scheduling signatures are described. |
| Application parser | Section 3.3.2 is TBA; Section 3.12.1 gives a partial interface. |
| Shared state and `flow_map` | Mentioned without a complete API or execution semantics. |

The example snippets in this reference are illustrative declarations from the report, not compiler-validated complete programs. No current grammar or implementation was supplied for this extraction. Do not infer support for arbitrary C/C++ constructs or undocumented APIs from the language's C-like appearance.

