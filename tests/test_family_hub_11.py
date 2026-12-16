"""Synthetic Family Hub 11 resource shapes. No network or appliance credentials."""

from custom_components.localthings.registry.adapter import _key, flatten
from custom_components.localthings.registry.by_type import resolve
from custom_components.localthings.registry.discovery import discover
from custom_components.localthings.registry.entities import BinarySensorDesc

_ALARMS = "/alarms/vs/0"
_DRLC = "/drlc/vs/0"
_SAVING = "x.com.samsung.da.realSaving"
_ITEMS = "x.com.samsung.da.items"


def _alarm(code, state):
    return {"x.com.samsung.da.code": code, "x.com.samsung.da.state": state}


def _resources():
    resources = {
        "/information/vs/0": {"x.com.samsung.da.modelNum": "26K_REF_LCD_FHUB11.0"},
        _ALARMS: {
            _ITEMS: [
                _alarm("Fridge_Door_Alarm", "none"),
                _alarm("Freeze_Door_Alarm", "none"),
            ]
        },
        _DRLC: {_SAVING: "On"},
        "/energy/ailevel/vs/0": {"aiLevel": "2", "supportedAiLevel": ["1", "2"]},
        "/energy/consumption/vs/0": {
            "x.com.samsung.da.instantaneousPower": "86",
            "x.com.samsung.da.instantaneousPowerUnit": "W",
            "x.com.samsung.da.cumulativePower": "12340",
            "x.com.samsung.da.cumulativeUnit": "Wh",
        },
        "/filter/waterfilter/vs/0": {
            "x.com.samsung.da.filterUsage": "40",
            "x.com.samsung.da.filterStatus": "normal",
        },
        "/refrigeration/vs/0": {
            "x.com.samsung.da.rapidFridge": "Off",
            "x.com.samsung.da.rapidFreezing": "On",
        },
    }
    for room, current, target, limits in (
        ("cooler", 5, 4, [1, 7]),
        ("freezer", -19, -18, [-23, -15]),
    ):
        resources[f"/door/{room}/0"] = {"openState": "Closed"}
        for kind, value in (("current", current), ("desired", target)):
            resources[f"/temperature/{kind}/{room}/0"] = {
                "temperature": value,
                "units": "C",
                "range": limits,
            }
    for slot, name in (("one", "ICE_MAKER"), ("two", "CUBED_ICE"), ("three", "ICE_BITES")):
        resources[f"/icemaker/{slot}/vs/0"] = {
            "x.com.samsung.da.iceMaker.name": name,
            "x.com.samsung.da.iceMaker.state": "On" if slot == "two" else "Off",
            "x.com.samsung.da.iceMaker.type": "toggle",
            "x.com.samsung.da.iceMaker.iceMakingStatus": "ICESTATUS_STOP",
        }
    return resources


def _discover(resources):
    reg = resolve(resources)
    assert reg and reg.name == "refrigerator"
    missing = []
    bound = discover(resources, reg.capabilities, reg.pattern_capabilities, log=missing.append)
    assert not missing
    return bound


def test_fhub11_compartments_ice_and_metering():
    resources = _resources()
    bound = _discover(resources)
    state = flatten(bound, resources)
    assert (state["cooler_temperature"], state["cooler_setpoint"]) == (5, 4)
    assert (state["freezer_temperature"], state["freezer_setpoint"]) == (-19, -18)
    assert (state["rapid_fridge"], state["rapid_freezing"]) == (False, True)
    assert (state["power_watts"], state["energy_kwh"]) == (86, 12.34)
    assert (state["filter_usage"], state["filter_status"]) == ("40", "normal")
    for slot in ("one", "two", "three"):
        assert state[f"icemaker_{slot}_enabled"] is (slot == "two")
        assert state[f"icemaker_{slot}_making_status"] == "icestatus_stop"
    new_keys = {"fridge_door_alarm", "freezer_door_alarm", "energy_saving_active"}
    additions = [b for b in bound if _key(b) in new_keys]
    assert len(additions) == 3
    assert all(isinstance(b.desc, BinarySensorDesc) for b in additions)


def test_fhub11_door_alarms_are_independent_of_contacts_and_each_other():
    resources = _resources()
    bound = _discover(resources)
    resources["/door/cooler/0"]["openState"] = "Open"
    state = flatten(bound, resources)
    assert state["door_cooler_open"] is True
    assert state["fridge_door_alarm"] is False
    assert state["freezer_door_alarm"] is False
    for room, other in (("fridge", "freezer"), ("freezer", "fridge")):
        code = "Fridge_Door_Alarm" if room == "fridge" else "Freeze_Door_Alarm"
        items = resources[_ALARMS][_ITEMS]
        items.insert(0, _alarm(code, "Created"))
        state = flatten(bound, resources)
        assert state[f"{room}_door_alarm"] is True
        assert state[f"{other}_door_alarm"] is False
        assert state["alarm_code"] == code
        items[0] = _alarm(code, "Deleted")
        assert flatten(bound, resources)[f"{room}_door_alarm"] is False


def test_fhub11_partial_door_update_does_not_claim_closed():
    resources = _resources()
    bound = _discover(resources)
    for reading, expected in (
        ({"openState": "Open"}, True),
        ({}, None),
        ({"openState": "unknown"}, None),
        ({"openState": "Closed"}, False),
        ({"x.com.samsung.da.openState": "Close"}, False),
    ):
        resources["/door/cooler/0"] = reading
        state = flatten(bound, resources)
        assert state["door_cooler_open"] is expected
        assert state["door_freezer_open"] is False


def test_fhub11_energy_saving_can_stop_without_changing_level():
    resources = _resources()
    bound = _discover(resources)
    for value, expected in (("On", True), ("Off", False), ("unknown", None), (None, None)):
        resources[_DRLC][_SAVING] = value
        state = flatten(bound, resources)
        assert state["energy_saving_active"] is expected
        assert state["ai_energy_level"] == "2"


def test_fhub11_does_not_invent_a_clear_alarm_or_saving_state():
    resources = _resources()
    bound = _discover(resources)
    resources[_DRLC] = {}
    for items in (None, [], [None], [_alarm("FilterAlarm", "Created")]):
        resources[_ALARMS] = {_ITEMS: items}
        state = flatten(bound, resources)
        assert "fridge_door_alarm" not in state
        assert "freezer_door_alarm" not in state
        assert "energy_saving_active" not in state
    resources[_ALARMS] = {_ITEMS: [_alarm("Fridge_Door_Alarm", "unexpected")]}
    state = flatten(bound, resources)
    assert state["fridge_door_alarm"] is None
    assert "freezer_door_alarm" not in state
