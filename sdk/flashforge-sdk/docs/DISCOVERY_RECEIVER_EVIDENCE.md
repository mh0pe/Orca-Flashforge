# Discovery probe receiver evidence

Analysis date: December 8, 2026, America/Los_Angeles.

## Exact result

The retained Creator 5 Pro firmware's normal discovery receiver does not parse
the UDP probe payload. It returns a 280-byte advertisement to the source IP and
port reported by `recvfrom`. The last two bytes of the desktop's eight-byte
probe therefore do not select or gate that receiver's normal response.

This closes the static receiver question for the exact original artifact below.
It does not establish a universal Flashforge probe format, give the tail a new
meaning, or add physical-printer execution evidence. The six endpoint bytes
and the eight-byte length in the SDK continue to follow the recovered desktop
sender, even though this particular receiver uses the UDP source endpoint.

## Input identity and method

| Item | Identity |
| --- | --- |
| Original input | `firmwareExe`, 17,077,872 bytes |
| SHA-256 | `43fd21cd0a7566e7580b42ddb0024bc9d92f4fed2d32fb93f4c2b3cdd6c8c81d` |
| Architecture | ELF32 little-endian MIPS32r2 |
| Retained source package | `Flashforge-Crosscarve-Evidence-20261208.zip`, member `inputs/firmware/firmwareExe` |
| Normal receiver body | `0x008d4cb0..0x008d509c`, 1,004 original bytes |
| Receiver body SHA-256 | `d7c100c79defc5ef218687d4d060d58392b5f7a29a831c410a6967ee13f48a7b` |

Original ELF program headers map virtual addresses to file bytes. Original
`.eh_frame` FDEs bound each selected function. Original `.pdr` entries were
cross-checked where present; the three plain receiver/thread helpers have no
matching `.pdr` entry, and several C++ methods have duplicate entries. Neither
absence nor duplication was replaced with synthetic metadata.

Capstone 5.0.6 decoded the complete fixed-width words in ten selected functions,
9,024 original bytes. pyelftools 0.32 read ELF metadata. The import identities
below were independently reconstructed from the original `.rel.plt`, dynamic
symbol table and PLT stub instructions. These are static decodes and metadata
checks, not executed instruction observations. Ghidra was not run in this
follow-up. Earlier selected-job and Ghidra coverage denominators are unchanged.

The machine-readable [evidence index](DISCOVERY_RECEIVER_EVIDENCE.json) binds
function ranges and their hashes to this input. The separately preserved
analysis receipt includes original byte slices, instruction listings, ELF
import bindings and the export script. Vendor executable implementation is
not included in the SDK's source modules.

## Caller, socket and response chain

| Original address | Established fact |
| --- | --- |
| `0x00a57a64` / `0x00a57a6c` | Constructor arguments contain broadcast port 48899 and multicast port 19000. |
| `0x00a57a8c` | Calls the multicast object's constructor at `0x008d2e40`. |
| `0x008d2ed0..0x008d2ee4` | Stores those ports in separate object fields used by the two socket builders. |
| `0x008d408c` | Builds the multicast UDP socket, binds the configured multicast port and joins `225.0.0.9` through `0x008d4794`. |
| `0x008d4474` | Builds the broadcast UDP socket and binds the configured broadcast port. |
| `0x008d3e30` | Starts the thread at `0x008d509c`. |
| `0x008d5634`, `0x008d5714`, `0x008d57f4`, `0x008d58d4` | Both multicast and both broadcast branches invoke the same receiver at `0x008d4cb0`. |
| `0x008d510c..0x008d51ac` | Initializes the advertisement independently of any received probe. |
| `0x008d54b4..0x008d5594` | Refreshes printer identity, status and binding fields before handling a readable socket. |

The response offsets agree with the desktop decoder. This is independent
device-side corroboration of that framing, not a change to the decoder's
strict string, length or nonzero-port validation policies.

## Normal receive path and payload use

The receiver copies the prepared 280-byte advertisement into local storage
and obtains the socket's local IP through `getsockname` before receiving.
That local address updates the response, independently of the probe bytes.

| Original address | Established normal-path behavior |
| --- | --- |
| `0x008d4d44..0x008d4d68` | Calls `recvfrom` with a payload buffer and a separate source `sockaddr`. |
| `0x008d4d74..0x008d4d88` | A negative receive result returns a receive error. A normal eight-byte result proceeds. |
| `0x008d4d8c..0x008d4d98` | Appends a terminator at the reported payload length. |
| `0x008d4dfc..0x008d4e1c` | Supplies the payload as a string argument to a fixed diagnostic format. |
| `0x008d5030..0x008d5054` | Calls `sendto` with the prepared 280-byte advertisement and the source address returned by `recvfrom`. |
| `0x008d5060..0x008d5078` | Checks send success and returns success or the socket error. |

There is no payload comparison, field extraction or content-dependent branch
between the normal receive result and the response. Neither the endpoint
bytes nor the final two bytes are copied into the destination address.

The diagnostic format is the original constant at `0x00eacf48`. The payload
is an argument to a `%s` conversion; it is not the format string. The logger
at `0x00627fc4` forwards the fixed format to imported `vsnprintf` at
`0x0131ffe0`. Its return value is unused by the receiver. On the ordinary
logging path, the diagnostic cannot change the acceptance decision or reply
endpoint. This analysis does not claim a runtime result for unrelated logger,
OS, network or exceptional failures.

## SDK policy

`ProbeProfile::Creator5ProFirmware43fd21` is serialized as
`"creator5_pro_firmware_43fd21"`. It identifies exactly the input SHA-256 above.
The profile supplies `[0, 0]` as canonical tail bytes for this receiver. Zero
is an SDK choice based on the absence of receiver interpretation, not a
recovered constant from the desktop sender.

`encode_probe_for_profile` preserves the desktop's first six bytes and total
length. `DiscoveryConfig::for_profile` chooses only the tail. The host still
selects its local interface, explicit destinations, deadline and result limits.
The generic `encode_probe` and serialized `DiscoveryConfig` continue to require
explicit tail bytes. There is no profile autodetection or generic default.

The new Rust tests check exact profile encoding, artifact identity, unknown
profile rejection and preservation of the generic configuration requirement.
They do not emulate or execute this firmware. Their execution status belongs
in the SDK's separate validation record after integration.
