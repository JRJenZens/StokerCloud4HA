"""Decode NBE V2 controller telemetry. All temperatures come from the named probe."""

from dataclasses import dataclass
from math import isfinite


class OfflineError(Exception):
    """The boiler is not connected to StokerCloud."""


class DataError(Exception):
    """StokerCloud returned a response that cannot identify a controller."""


# NBE selector positions are 1-based; the values are field IDs, not positions.
# Boiler field 2 explicitly requests the target, field 3 is the smoke probe.
SCREEN = ",".join(
    f"{group}{position},{field}"
    for group, fields in (
        ("b", (2, 3, 5, 4, 6, 7, 12, 13, 17, 10)),
        ("h", (1, 2, 3, 4, 6)),
        ("d", (1, 2)),
        ("w", (7,)),
    )
    for position, field in enumerate(fields, start=1)
)


def number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(str(value).strip().replace(",", "."))
    except (ValueError, TypeError):
        return None
    return result if isfinite(result) else None


def first_number(*values, temperature=False):
    for value in values:
        result = number(value)
        if result is None:
            continue
        if temperature and (result <= -100 or result >= 999):
            continue
        return result
    return None


def flag(value):
    return {"0": False, "off": False, "false": False,
            "1": True, "on": True, "true": True}.get(str(value).strip().lower())


def field_map(payload, group):
    rows = payload.get(group, ())
    if not isinstance(rows, list):
        return {}
    return {str(row["id"]): row.get("value") for row in rows
            if isinstance(row, dict) and "id" in row}


@dataclass
class Snapshot:
    serial: str
    values: dict
    field_ids: dict


def decode(payload):
    if flag(payload.get("notconnected")) is True:
        raise OfflineError("Fyret er offline på StokerCloud.")
    serial = str(payload.get("serial") or "").strip()
    if not serial.isdigit():
        raise DataError("Svaret mangler styringens serienummer.")
    misc = payload.get("miscdata")
    if not isinstance(misc, dict):
        raise DataError("Svaret mangler driftsdata.")
    rows = {group: field_map(payload, group) for group in
            ("frontdata", "boilerdata", "hopperdata", "dhwdata", "weatherdata")}
    front = rows["frontdata"].get
    boiler = rows["boilerdata"].get
    hopper = rows["hopperdata"].get
    dhw = rows["dhwdata"].get
    weather = rows["weatherdata"].get
    status = misc.get("state")
    state_code = status.get("value") if isinstance(status, dict) else status
    flue = first_number(boiler("3"), temperature=True)
    values = {
        "running": flag(misc.get("running")),
        "alarm": flag(misc.get("alarm")),
        "state_code": state_code if isinstance(state_code, str) and state_code.startswith("state_") else None,
        "boiler": first_number(front("boilertemp"), boiler("1"), temperature=True),
        "target": first_number(boiler("2"), front("-wantedboilertemp"), front("wantedboilertemp"), temperature=True),
        "flue": None if flue == -99 else flue,
        "shaft": first_number(boiler("7"), temperature=True),
        "return_temp": first_number(boiler("17"), temperature=True),
        "outside": first_number(weather("7"), temperature=True),
        "dhw": first_number(front("dhw"), dhw("1"), temperature=True),
        "dhw_target": first_number(front("dhwwanted"), dhw("2"), temperature=True),
        "power": first_number(misc.get("output"), boiler("5")),
        "load": first_number(misc.get("outputpct"), boiler("4")),
        "light": first_number(boiler("6")),
        "oxygen": first_number(boiler("12")),
        "oxygen_target": first_number(boiler("13"), front("refoxygen")),
        "flow": first_number(boiler("10")),
        "hopper": first_number(front("hoppercontent"), hopper("1")),
        "auger": first_number(hopper("2")),
        "consumption_day": first_number(hopper("3")),
        "consumption_total": first_number(hopper("4")),
        "consumption_area": first_number(hopper("6")),
    }
    # Keep diagnostic data to field IDs; raw responses can include private details.
    return Snapshot(serial, values, {k: sorted(v) for k, v in rows.items()})
