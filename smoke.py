import asyncio
import pathlib
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from homeassistant import bootstrap, loader
from homeassistant.config_entries import ConfigEntries
from homeassistant.core import HomeAssistant

from custom_components import mitolight as ml
from tests.test_ml4 import ControlPanel, Panel


async def main():
    with tempfile.TemporaryDirectory() as folder:
        pathlib.Path(folder, "custom_components").symlink_to(
            pathlib.Path.cwd() / "custom_components"
        )
        h = HomeAssistant(folder)
        h.config.skip_pip = True
        loader.async_setup(h)
        h.config_entries = ConfigEntries(h, {})
        await loader.async_get_custom_components(h)
        await bootstrap.async_load_base_functionality(h)
        h.config.components.add("bluetooth")
        info = SimpleNamespace(
            name="ML4 TEST",
            address="00:11:22:33:44:55",
            device=object(),
            service_uuids=[ml.SERVICE],
        )
        with (
            patch.object(
                ml.bluetooth, "async_discovered_service_info", return_value=[info]
            ),
            patch.object(ml.bluetooth, "async_address_present", return_value=True),
            patch.object(ml.bluetooth, "async_track_unavailable") as lost,
            patch.object(ml.bluetooth, "async_register_callback") as seen,
        ):
            result = await h.config_entries.flow.async_init(
                "mitolight", context={"source": "user"}
            )
            result = await h.config_entries.flow.async_configure(
                result["flow_id"], {"address": info.address}
            )
            assert result["step_id"] == "confirm"
            result = await h.config_entries.flow.async_configure(
                result["flow_id"], {"password": "000000"}
            )
            await h.async_block_till_done()
            print(result["type"], result["result"].state, h.states.async_entity_ids())
            assert len(h.states.async_entity_ids()) == 13
            visible = next(
                k
                for k in h.states.async_entity_ids()
                if k.endswith("bluetooth_visible")
            )
            assert h.states.get(visible).state == "on"
            panel = Panel()
            with (
                patch.object(
                    ml.bluetooth, "async_last_service_info", return_value=info
                ),
                patch.object(ml, "establish_connection", return_value=panel),
            ):
                await h.services.async_call(
                    "button",
                    "press",
                    {"entity_id": h.states.async_entity_ids("button")[0]},
                    blocking=True,
                )
                panel.disconnect.assert_awaited_once()
                assert {
                    h.states.get(k).state for k in h.states.async_entity_ids("sensor")
                } >= {"ok", "50", "0", "600", "10"}
            control = ControlPanel()
            with (
                patch.object(
                    ml.bluetooth, "async_last_service_info", return_value=info
                ),
                patch.object(ml, "establish_connection", return_value=control),
            ):
                switch = h.states.async_entity_ids("switch")[0]
                timer = next(
                    k for k in h.states.async_entity_ids("number") if "duration" in k
                )
                await h.services.async_call(
                    "number",
                    "set_value",
                    {"entity_id": timer, "value": 7},
                    blocking=True,
                )
                assert float(h.states.get(timer).state) == 7 and not control.running
                await h.services.async_call(
                    "switch", "turn_on", {"entity_id": switch}, blocking=True
                )
                assert h.states.get(switch).state == "on"
                await h.services.async_call(
                    "switch", "turn_off", {"entity_id": switch}, blocking=True
                )
                assert h.states.get(switch).state == "off"
            lost.call_args.args[1](info)
            assert h.states.get(visible).state == "off"
            seen.call_args.args[1](info, None)
            assert h.states.get(visible).state == "on"
            assert await h.config_entries.async_unload(result["result"].entry_id)


asyncio.run(main())
