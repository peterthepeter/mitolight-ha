"""Simulate whole sessions without real-time sleeps or a Bluetooth radio."""

import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock, patch

from custom_components import mitolight as ml
from custom_components.mitolight.countdown import Countdown

START = datetime(2027, 1, 1, tzinfo=UTC)


def sample(remaining=360):
    return {"running": True, "duration": 360, "remaining": remaining}


class TestCountdown(unittest.TestCase):
    def setUp(self):
        self.clock = Countdown()
        self.clock.sync(sample(), 0, 0, START)

    def test_auto_and_expiry(self):
        for t in range(361):
            state = self.clock.render(t, "automatic", 120)
            self.assertEqual(state["remaining"], 360 - t)
            self.assertEqual(state["turn_due"], 180 <= t < 360)
        self.assertEqual(state["progress"], 100)
        self.assertFalse(state["running"])
        self.assertIsNone(state["end"])

    def test_panel_start_detected_late(self):
        # The BLE status arrived 27 s after start, channels finished 2.5 s later.
        clock = Countdown()
        clock.sync(sample(333), 27, 29.5, START + timedelta(seconds=29.5))
        before = clock.render(119.99, "manual", 120)
        self.assertEqual(before["end"], START + timedelta(minutes=6))
        self.assertEqual(before["until_turn"], 1)
        after = clock.render(120, "manual", 120)
        self.assertTrue(after["turn_due"])
        self.assertEqual(after["remaining"], 240)
        self.assertEqual(after["progress"], 33.3)

    def test_off_and_invalid(self):
        for mode, offset in [("off", 120), ("manual", 360), ("manual", 450)]:
            state = self.clock.render(200, mode, offset)
            self.assertFalse(state["turn_due"])
            self.assertIsNone(state["until_turn"])

    def test_resync_and_reconnect(self):
        self.assertTrue(self.clock.render(120, "manual", 120)["turn_due"])
        end = self.clock.end.timestamp()
        self.clock.sync(sample(241), 120, 120, START + timedelta(seconds=120), end)
        self.assertTrue(self.clock.render(120, "manual", 120)["turn_due"])
        self.assertFalse(self.clock.render(121, "off", 120)["turn_due"])
        self.assertFalse(self.clock.render(122, "manual", 120)["turn_due"])
        reloaded = Countdown()
        reloaded.sync(sample(230), 130, 130, START + timedelta(seconds=130), end)
        self.assertFalse(reloaded.render(130, "manual", 120)["turn_due"])

    def test_stop_and_next_session(self):
        self.clock.render(120, "manual", 120)
        self.clock.sync({"running": False}, 121, 121, START)
        self.assertFalse(self.clock.render(122, "manual", 120)["turn_due"])
        self.clock.sync(sample(), 130, 130, START + timedelta(seconds=130))
        self.assertTrue(self.clock.render(250, "manual", 120)["turn_due"])

    def test_no_stale_signal(self):
        self.assertFalse(self.clock.render(300, "automatic", 120)["turn_due"])


class TestIntervals(unittest.IsolatedAsyncioTestCase):
    async def test_poll_and_tick(self):
        from tempfile import TemporaryDirectory

        from homeassistant.core import HomeAssistant

        with TemporaryDirectory() as tmp:
            hass = HomeAssistant(tmp)
            entry = Mock(options={}, unique_id="ML4")
            coordinator = ml.Diagnostic(hass, entry)
            coordinator.monitoring = coordinator.visible = True
            active = False

            async def read(replies, change):
                replies.values.update(sample())
                replies.values["running"] = active
                replies.status_at = 100
                return "ok"

            with (
                patch.object(coordinator, "_read", side_effect=read) as reader,
                patch.object(ml, "monotonic", return_value=100) as now,
                patch.object(ml, "async_call_later") as later,
            ):
                await coordinator._poll(None)
                self.assertEqual(later.call_args.args[1], 30)
                self.assertEqual(coordinator.data["remaining"], 0)
                active = True
                await coordinator._poll(None)
                self.assertEqual(later.call_args.args[1], 15)
                now.return_value = 101
                coordinator._tick(None)
                self.assertEqual(later.call_args.args[1], 1)
                self.assertEqual(coordinator.data["remaining"], 359)
                self.assertEqual(reader.await_count, 2)
                coordinator._lost(None)
                await coordinator._poll(None)
                self.assertEqual(reader.await_count, 2)
                self.assertFalse(coordinator.data["turn_due"])
                self.assertNotIn("remaining", coordinator.data)
                coordinator._seen(None, None)
                self.assertEqual(later.call_args.args[1], 1)
                coordinator.stop()
                self.assertIsNone(coordinator.cancel_poll)
