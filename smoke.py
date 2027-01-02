import asyncio
import pathlib
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from homeassistant import bootstrap, loader
from homeassistant.components.brands import BrandsIntegrationView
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
        integrations = await loader.async_get_custom_components(h)
        assert integrations["mitolight"].has_branding
        view = BrandsIntegrationView(h)
        brand = pathlib.Path("custom_components/mitolight/brand")
        for scale in ("", "@2x"):
            for name in ("icon", "dark_icon", "logo", "dark_logo"):
                image = f"{name}{scale}.png"
                response = await view._serve_from_custom_integration("mitolight", image)
                # The same app icon is used for both themes via HA's fallback.
                expected = brand / image.replace("dark_icon", "icon")
                assert response is not None and response.content_type == "image/png"
                assert response.body.startswith(b"\x89PNG\r\n\x1a\n")
                assert response.body == expected.read_bytes(), image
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
            patch.object(
                ml.bluetooth, "async_track_unavailable", return_value=lambda: None
            ) as lost,
            patch.object(
                ml.bluetooth, "async_register_callback", return_value=lambda: None
            ) as seen,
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
            assert len(h.states.async_entity_ids()) == 19
            visible = next(
                k
                for k in h.states.async_entity_ids()
                if k.endswith("bluetooth_visible")
            )
            assert h.states.get(visible).state == "on"
            mode = h.states.async_entity_ids("select")[0]
            offset = next(
                k for k in h.states.async_entity_ids("number") if "turn_after" in k
            )
            due = next(
                k for k in h.states.async_entity_ids("binary_sensor") if "turn_due" in k
            )
            assert h.states.get(mode).state == "automatic"
            assert float(h.states.get(offset).state) == 2
            await h.services.async_call(
                "select",
                "select_option",
                {"entity_id": mode, "option": "manual"},
                blocking=True,
            )
            await h.services.async_call(
                "number",
                "set_value",
                {"entity_id": offset, "value": 2.5},
                blocking=True,
            )
            entry = result["result"]
            assert (
                entry.options["turn_seconds"] == 150
                and entry.options["turn_mode"] == "manual"
            )
            assert h.states.get(mode).state == "manual"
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
                clock = entry.runtime_data.clock
                assert h.states.get(due).state == "off"
                with patch.object(ml, "monotonic", return_value=clock.deadline - 270):
                    entry.runtime_data._publish(entry.runtime_data.data)
                    assert h.states.get(due).state == "on"
                    assert entry.options.get("turn_end")
                await h.services.async_call(
                    "switch", "turn_off", {"entity_id": switch}, blocking=True
                )
                assert h.states.get(switch).state == "off"
                assert h.states.get(due).state == "off"
            lost.call_args.args[1](info)
            assert h.states.get(visible).state == "off"
            assert (
                entry.runtime_data.cancel_poll is None
                and entry.runtime_data.cancel_tick is None
            )
            seen.call_args.args[1](info, None)
            assert h.states.get(visible).state == "on"
            coordinator = entry.runtime_data
            assert coordinator.cancel_poll
            assert await h.config_entries.async_unload(result["result"].entry_id)
            assert not coordinator.monitoring and coordinator.cancel_poll is None


asyncio.run(main())
