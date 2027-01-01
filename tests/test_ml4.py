import asyncio
import unittest
from tempfile import TemporaryDirectory
from types import MappingProxyType, SimpleNamespace
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import ConfigEntries, ConfigEntry
from homeassistant.core import HomeAssistant

from custom_components import mitolight as ml
from custom_components.mitolight import (
    binary_sensor,
    button,
    config_flow,
    sensor,
)
from custom_components.mitolight import protocol as p


class Panel:
    def __init__(self):
        self.sent = []
        self.disconnect = AsyncMock()
        self.frames = [
            "2a ff 00 00 00 ff 0a",
            "2a ff 10 00 05 01 02 58 00 0a 79 0a",
            "2a ff 40 00 04 00 32 00 00 75 0a",
            "2a ff 40 00 04 01 00 00 00 44 0a",
        ]

    async def start_notify(self, uuid, cb):
        assert uuid == p.NOTIFY
        self.cb = cb

    async def write_gatt_char(self, uuid, data, response):
        assert uuid == p.WRITE and response
        await asyncio.sleep(0)
        self.sent.append(data.hex())
        frame = bytes.fromhex(self.frames.pop(0))
        self.cb(None, frame[:4])
        self.cb(None, frame[4:])


class TestSession(unittest.IsolatedAsyncioTestCase):
    async def test_complete(self):
        panel = Panel()
        replies = p.Replies()
        self.assertEqual(await p.query(panel, replies, "000000", 0.01), "ok")
        self.assertEqual(
            panel.sent[1:], ["3aff1000000f0a", "3aff40000100400a", "3aff40000101410a"]
        )
        self.assertEqual(
            [bytes.fromhex(data)[2] for data in panel.sent], [0, 16, 64, 64]
        )
        self.assertEqual(
            replies.values,
            {"running": True, "duration": 600, "remaining": 10, "red": 50, "nir": 0},
        )

    async def test_bad_checksum_and_combined(self):
        panel = Panel()
        panel.frames[1] = panel.frames[1].replace("79", "00") + panel.frames[2]
        panel.frames[2] = ""
        replies = p.Replies()
        self.assertEqual(await p.query(panel, replies, "000000", 0.01), "partial")
        self.assertEqual(replies.errors, 1)
        self.assertEqual(replies.values, {"red": 50, "nir": 0})

    async def test_real_ml4_replies(self):
        panel = Panel()
        panel.frames[1:] = [
            "2a 01 10 00 05 00 01 68 01 68 e8 0a",
            "2a 01 40 00 03 64 00 00 a8 0a",
            "2a 01 40 00 03 64 00 00 a8 0a",
        ]
        replies = p.Replies()
        self.assertEqual(await p.query(panel, replies, "000000", 0.1), "ok")
        self.assertEqual(
            replies.values,
            {
                "duration": 360,
                "remaining": 360,
                "running": False,
                "red": 100,
                "nir": 100,
            },
        )

    async def test_untagged_channels(self):
        panel = Panel()
        panel.frames[2:] = [
            "2a 01 40 00 03 32 00 00 76 0a",
            "2a 01 40 00 03 00 00 00 44 0a",
        ]
        replies = p.Replies()
        self.assertEqual(await p.query(panel, replies, "000000", 0.1), "ok")
        self.assertEqual((replies.values["red"], replies.values["nir"]), (50, 0))

    async def test_no_misassigned_late_reply(self):
        panel = Panel()
        panel.frames[2] = ""
        replies = p.Replies()
        self.assertEqual(await p.query(panel, replies, "000000", 0.01), "partial")
        self.assertEqual(len(panel.sent), 3)
        replies.receive(None, bytes.fromhex("2a 01 40 00 03 64 00 00 a8 0a"))
        self.assertNotIn("nir", replies.values)
        self.assertNotIn("red", replies.values)

    async def test_no_handshake(self):
        panel = Panel()
        panel.frames[0] = ""
        self.assertEqual(
            await p.query(panel, p.Replies(), "000000", 0.01), "auth_timeout"
        )
        self.assertEqual(len(panel.sent), 1)

    async def test_ha(self):
        with TemporaryDirectory() as folder:
            hass = HomeAssistant(folder)
            hass.config_entries = ConfigEntries(hass, {})
            info = SimpleNamespace(
                name="ML4 TEST",
                address="00:11:22:33:44:55",
                device=object(),
                service_uuids=[p.SERVICE],
            )
            flow = config_flow.MitoFlow()
            flow.hass = hass
            flow.context = {"source": "user"}
            with patch.object(
                ml.bluetooth, "async_discovered_service_info", return_value=[info]
            ):
                form = await flow.async_step_user()
                self.assertEqual(form["step_id"], "user")
                result = await flow.async_step_user({"address": info.address})
                self.assertEqual(result["step_id"], "confirm")
                invalid = await flow.async_step_confirm({"password": "bad"})
                self.assertEqual(invalid["errors"]["password"], "invalid_code")
                result = await flow.async_step_confirm({"password": "000000"})
                self.assertEqual(result["data"]["address"], info.address)
            entry = ConfigEntry(
                domain=ml.DOMAIN,
                version=1,
                minor_version=1,
                data=result["data"],
                source="user",
                title=result["title"],
                unique_id=info.address,
                options={},
                discovery_keys=MappingProxyType({}),
                subentries_data=[],
            )
            entry.runtime_data = ml.Diagnostic(hass, entry)
            entities = []
            for platform in [sensor, button, binary_sensor]:
                await platform.async_setup_entry(hass, entry, entities.extend)
            self.assertEqual(len({e.unique_id for e in entities}), 13)
            by_key = {e.key: e for e in entities}
            self.assertEqual(by_key["result"].native_value, "idle")
            panel = Panel()
            with (
                patch.object(
                    ml.bluetooth, "async_last_service_info", return_value=info
                ) as lookup,
                patch.object(ml, "establish_connection", return_value=panel) as connect,
            ):
                await asyncio.gather(
                    by_key["read"].async_press(), by_key["read"].async_press()
                )
                connect.assert_awaited_once()
                panel.disconnect.assert_awaited_once()
                self.assertTrue(by_key["running"].is_on)
                self.assertEqual(by_key["red"].native_value, 50)
                panel.start_notify = AsyncMock(side_effect=ml.BleakError("failed"))
                await by_key["read"].async_press()
                self.assertEqual(panel.disconnect.await_count, 2)
                self.assertEqual(by_key["result"].native_value, "connection_error")
                self.assertIsNone(by_key["red"].native_value)
                lookup.return_value = None
                await by_key["read"].async_press()
                self.assertEqual(by_key["result"].native_value, "not_seen")


class ControlPanel(Panel):
    """Simulate ML4 with untagged channel replies and direct command readback."""

    def __init__(self):
        super().__init__()
        self.running = False
        self.duration = 360
        self.channels = [75, 25]
        self.ignore = False

    async def write_gatt_char(self, uuid, data, response):
        assert uuid == p.WRITE and response
        assert data[-2] == sum(data[1:-2]) % 256
        self.sent.append(data.hex())
        command = data[2]
        payload = data[5:-2]
        if command == 0:
            answer = b""
        elif command == 16:
            answer = bytes([self.running]) + self.duration.to_bytes(2, "big") * 2
        elif command == 64:
            answer = bytes([self.channels[payload[0]], 0, 0])
        else:
            if self.ignore:
                return
            if command == 32:
                self.running = bool(payload[0])
            elif command == 49:
                self.duration = int.from_bytes(payload, "big")
            elif command == 65:
                self.channels[payload[0]] = payload[1]
            else:
                raise AssertionError(command)
            return
        body = bytes([1, command, 0, len(answer)]) + answer
        self.cb(None, b"*" + body + bytes([sum(body) % 256, 10]))


class TestControl(unittest.IsolatedAsyncioTestCase):
    async def test_controls(self):
        panel = ControlPanel()
        for change, frame in [
            (("duration", 10), "3aff31000202588c0a"),
            (("red", 50), "3aff4100020032740a"),
            (("nir", 50), "3aff4100020132750a"),
            (("running", True), "3aff20000101210a"),
            (("running", False), "3aff20000100200a"),
        ]:
            panel.sent.clear()
            replies = p.Replies()
            self.assertEqual(
                await p.query(panel, replies, "000000", 0.1, change=change), "ok"
            )
            self.assertEqual(panel.sent.count(frame), 1)
            self.assertEqual(panel.running, change == ("running", True))
        self.assertEqual(panel.sent[1], frame)
        self.assertEqual(panel.channels, [50, 50])
        self.assertEqual(panel.duration, 600)

    async def test_unconfirmed_start_is_not_retried(self):
        panel = ControlPanel()
        panel.ignore = True
        replies = p.Replies()
        self.assertEqual(
            await p.query(panel, replies, "000000", 0.1, change=("running", True)),
            "unconfirmed",
        )
        self.assertFalse(replies.values["running"])
        self.assertEqual(panel.sent.count("3aff20000101210a"), 1)

    async def test_guardrails(self):
        panel = ControlPanel()
        for invalid in [
            ("duration", 0),
            ("duration", 21),
            ("nir", -1),
            ("red", 101),
            ("red", 1.5),
            ("other", 0),
        ]:
            with self.assertRaises(ValueError):
                p._control(*invalid)
        panel.running = True
        self.assertEqual(
            await p.query(panel, p.Replies(), "000000", 0.1, change=("duration", 3)),
            "busy_timer",
        )
        self.assertEqual(
            await p.query(panel, p.Replies(), "000000", 0.1, change=("running", True)),
            "ok",
        )
        panel.running = False
        panel.channels = [0, 0]
        self.assertEqual(
            await p.query(panel, p.Replies(), "000000", 0.1, change=("running", True)),
            "check_settings",
        )
        self.assertTrue(all(bytes.fromhex(f)[2] in (0, 16, 64) for f in panel.sent))
