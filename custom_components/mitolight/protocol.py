"""ML4 requests, session controls and validated replies."""

import asyncio
import struct
from time import monotonic

SERVICE = "0000fff0-0000-1000-8000-00805f9b34fb"
NOTIFY = SERVICE.replace("fff0", "fff1")
WRITE = SERVICE.replace("fff0", "fff2")


def _request(command: int, data: bytes = b"") -> bytes:
    body = struct.pack(">BBH", 255, command, len(data)) + data
    return b":" + body + bytes((sum(body) % 256, 10))


QUERIES = (
    ("status", _request(0x10)),
    ("red", _request(0x40, b"\x00")),
    ("nir", _request(0x40, b"\x01")),
)


class Replies:
    """Reassemble notifications using the payload length, including embedded LF."""

    def __init__(self):
        self.buffer = bytearray()
        self.values = {}
        self.events = {key: asyncio.Event() for key in ("auth", "status", "red", "nir")}
        self.errors = 0
        self.status_at = None
        self.pending = None

    def receive(self, sender, data):
        self.buffer.extend(data)
        while self.buffer:
            if self.buffer[0] != 0x2A:
                del self.buffer[:1]
                continue
            if len(self.buffer) < 5:
                return
            size = 7 + int.from_bytes(self.buffer[3:5], "big")
            if size > 512:
                self.errors += 1
                del self.buffer[:1]
                continue
            if len(self.buffer) < size:
                return
            frame = self.buffer[:size]
            if frame[-1] != 10 or sum(frame[1:-2]) % 256 != frame[-2]:
                self.errors += 1
                del self.buffer[:1]
                continue
            del self.buffer[:size]
            self._decode(frame[2], frame[5:-2])

    def _decode(self, command, data):
        if command == 0:
            # The app treats receipt as acknowledgement. Only data proves success.
            key = "auth"
        elif command == 0x10 and len(data) == 5 and data[0] in (0, 1):
            self.status_at = monotonic()
            running, duration, remaining = struct.unpack(">BHH", data)
            self.values.update(
                running=bool(running), duration=duration, remaining=remaining
            )
            key = "status"
        elif command == 0x40 and len(data) == 3 and data[0] <= 100:
            # ML4 omits the channel index. Only one request may be outstanding.
            key = self.pending
            if key not in ("red", "nir") or self.events[key].is_set():
                return
            self.values[key] = data[0]
        elif (
            command == 0x40 and len(data) == 4 and data[0] in (0, 1) and data[1] <= 100
        ):
            key = ("red", "nir")[data[0]]
            self.values[key] = data[1]
        else:
            if command in (0x10, 0x40):
                self.errors += 1
            return
        self.events[key].set()


def _control(key, value):
    """Build only supported commands. Timer input is in whole minutes."""
    if key == "running" and type(value) is bool:
        return _request(0x20, bytes([int(value)]))
    if type(value) is int:
        if key == "duration" and 1 <= value <= 20:
            return _request(0x31, struct.pack(">H", value * 60))
        if key in ("red", "nir") and 0 <= value <= 100:
            return _request(0x41, bytes([int(key == "nir"), value]))
    raise ValueError("Invalid ML4 control")


async def _snapshot(client, replies, timeout):
    for key, request in QUERIES:
        replies.pending = key
        await client.write_gatt_char(WRITE, request, response=True)
        try:
            await asyncio.wait_for(replies.events[key].wait(), timeout)
        except TimeoutError:
            if key == "red":
                # Never attribute a late untagged RED response to NIR.
                break
        finally:
            replies.pending = None
    if len(replies.values) == 5:
        return "ok"
    if replies.values:
        return "partial"
    return "invalid" if replies.errors else "no_data"


async def query(client, replies: Replies, code: str, timeout=4, *, change=None):
    """Subscribe before sending. Disconnect is handled by the caller."""
    await client.start_notify(NOTIFY, replies.receive)
    await client.write_gatt_char(
        WRITE, _request(0, code.encode("ascii")), response=True
    )
    try:
        await asyncio.wait_for(replies.events["auth"].wait(), timeout)
    except TimeoutError:
        return "auth_timeout"
    if change is None:
        return await _snapshot(client, replies, timeout)

    key, value = change
    request = _control(key, value)
    expected = value * 60 if key == "duration" else value
    # Stop always goes through immediately after authentication.
    if change != ("running", False):
        if await _snapshot(client, replies, timeout) != "ok":
            return "incomplete"
        state = replies.values
        if state[key] == expected:
            return "ok"
        if key == "duration" and state["running"]:
            return "busy_timer"
        if key == "running" and not (
            0 < state["remaining"] <= state["duration"] <= 1200
            and (state["red"] or state["nir"])
        ):
            return "check_settings"

    # Discard the previous snapshot before writing. Never repeat a control.
    replies.values.clear()
    await client.write_gatt_char(WRITE, request, response=True)
    await asyncio.sleep(0.35)
    replies.values.clear()
    for event in replies.events.values():
        event.clear()
    result = await _snapshot(client, replies, timeout)
    if replies.values.get(key) != expected:
        return "unconfirmed"
    return result
