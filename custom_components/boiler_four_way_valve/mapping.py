"""Valve position mapping for a cover-driven four-way boiler valve.

0 is closed and 100 is open.

A key is the opening at that exact temperature difference, or at that outdoor
temperature. Between two keys the value moves in a straight line. Outside the
keys, the nearest end of the line is kept.

The command then saves oil. Inside a deadband below the target the valve stays
where it is. At or above the target it follows the curve closed in one move.
Once that curve is already closed, the outdoor offset does not keep the valve
open. Further below the target it may open by only a few points per cycle, and
it may close by as many points as the curve asks.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from datetime import datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

CLOSED_POSITION = 0
OPEN_POSITION = 100

# Opening at each target − current difference. At the target the valve is
# already far enough open to put hot water through high-temperature steel
# radiators. A small deficit opens further. 0.2 °C above the target is
# closed. Between these keys the opening is a straight line.
DEFAULT_POSITION_MAPPING: dict[str, int] = {
    "-0.2": 0,
    "0.0": 26,
    "0.3": 40,
    "0.7": 52,
    "1.2": 68,
    "1.7": 84,
    "2.0": 100,
}

DEFAULT_EMERGENCY_POSITION = 32

# Room may sit this far below the target without the valve opening further.
DEFAULT_TEMPERATURE_DEADBAND = 0.3

# Largest opening added in one automatic cycle while the room is below the band.
DEFAULT_MAX_POSITION_INCREASE = 5

# Added to the indoor position. Negative values close the valve.
# Between keys the adjustment moves in a straight line.
DEFAULT_OUTDOOR_ADJUSTMENT: dict[str, int] = {
    "-10": 35,
    "-5": 20,
    "0": 10,
    "5": 0,
    "10": -15,
    "15": -40,
}

# 100 means the safety ceiling is off. The cover can be commanded to fully open.
DEFAULT_MAX_POSITION = 100

# A dead sensor keeps its last reading for this long before the emergency path.
SENSOR_HOLD_SECONDS = 10 * 60


class InvalidPositionMapping(ValueError):
    """Position mapping is missing or outside the 0–100 cover range."""


def reading_is_fresh(
    age_seconds: float | None, *, limit: float = SENSOR_HOLD_SECONDS
) -> bool:
    """Return True when a stored sensor reading is still under ``limit`` seconds old."""
    if age_seconds is None or not math.isfinite(age_seconds):
        return False
    return age_seconds < limit


def fresh_stored_reading(
    temperature: Any,
    stamp: Any,
    now: datetime,
    *,
    limit: float = SENSOR_HOLD_SECONDS,
) -> tuple[float, datetime] | None:
    """Return a persisted reading and the time it was taken when it is still fresh.

    A stamp in the future is treated as ``now``. A clock step between a restart
    must not stretch the 10-minute hold.
    """
    if isinstance(temperature, bool) or not isinstance(temperature, (int, float)):
        return None
    value = float(temperature)
    if not math.isfinite(value) or not isinstance(stamp, str):
        return None
    try:
        seen = datetime.fromisoformat(stamp)
    except ValueError:
        return None
    if seen.tzinfo is None or now.tzinfo is None:
        return None
    age = (now - seen).total_seconds()
    if not reading_is_fresh(age, limit=limit):
        return None
    if age < 0:
        return value, now
    return value, seen


def parse_position_mapping(raw: Mapping[Any, Any]) -> dict[float, float]:
    """Return the indoor map, or raise InvalidPositionMapping."""
    return _parse_mapping(
        raw,
        minimum=CLOSED_POSITION,
        maximum=OPEN_POSITION,
        value_label="cover position",
    )


def parse_outdoor_adjustment(raw: Mapping[Any, Any]) -> dict[float, float]:
    """Return the outdoor adjustment map, or raise InvalidPositionMapping."""
    return _parse_mapping(
        raw,
        minimum=-OPEN_POSITION,
        maximum=OPEN_POSITION,
        value_label="outdoor adjustment",
    )


def interpolate(mapping: Mapping[float, float], point: float) -> float:
    """Return the straight-line value of ``mapping`` at ``point``."""
    if not mapping:
        raise InvalidPositionMapping("Mapping is empty")

    keys = sorted(mapping)
    if point <= keys[0]:
        return float(mapping[keys[0]])
    if point >= keys[-1]:
        return float(mapping[keys[-1]])

    for index in range(1, len(keys)):
        right = keys[index]
        if point <= right:
            left = keys[index - 1]
            span = right - left
            if span == 0:
                return float(mapping[right])
            weight = (point - left) / span
            left_value = float(mapping[left])
            right_value = float(mapping[right])
            return left_value + weight * (right_value - left_value)
    return float(mapping[keys[-1]])


def position_for_difference(
    mapping: Mapping[float, float], difference: float
) -> float:
    """Return the opening on the indoor curve for target − current."""
    return interpolate(mapping, difference)


def cover_position(
    mapping: Mapping[float, float],
    *,
    current: float | None,
    target: float | None,
    emergency: float | None,
    hvac_off: bool,
) -> tuple[int, float | None]:
    """Return ``(position, rounded difference)``.

    ``hvac_off`` selects the lowest mapped position.
    A missing or non-finite temperature selects the emergency position.
    The difference is ``None`` in both of those cases.
    """
    if not mapping:
        raise InvalidPositionMapping("Position mapping is empty")

    if hvac_off:
        return to_cover_percent(min(mapping.values())), None

    if (
        current is None
        or target is None
        or not math.isfinite(current)
        or not math.isfinite(target)
    ):
        fallback = emergency if emergency is not None else min(mapping.values())
        return to_cover_percent(fallback), None

    difference = round(float(target) - float(current), 1)
    return to_cover_percent(position_for_difference(mapping, difference)), difference


def adjustment_for_outdoor(
    mapping: Mapping[float, float], outdoor: float
) -> float:
    """Return the outdoor adjustment on the straight line between keys."""
    return interpolate(mapping, outdoor)


def limit_position(position: float, max_position: float | None) -> int:
    """Clamp to 0–100, and never above ``max_position`` when that is below 100.

    A maximum of 100, or ``None``, disables the safety ceiling.
    """
    if not math.isfinite(position):
        raise InvalidPositionMapping("Cover position is not a finite number")

    ceiling = float(OPEN_POSITION)
    if (
        max_position is not None
        and math.isfinite(max_position)
        and max_position < OPEN_POSITION
    ):
        ceiling = max(float(CLOSED_POSITION), float(max_position))

    clamped = min(ceiling, max(float(CLOSED_POSITION), float(position)))
    return to_cover_percent(clamped)


def apply_outdoor_and_limit(
    position: float,
    *,
    outdoor: float | None,
    outdoor_mapping: Mapping[float, float] | None,
    max_position: float | None,
) -> tuple[int, float | None]:
    """Add the outdoor adjustment, then apply the safety ceiling.

    Returns ``(commanded position, adjustment)``. The adjustment is ``None``
    when outdoor temperature is not used. ``off`` must not call this: a stopped
    thermostat stays on the closed position from the indoor map.
    """
    raw = float(position)
    adjustment: float | None = None
    if (
        outdoor is not None
        and math.isfinite(outdoor)
        and outdoor_mapping
    ):
        adjustment = adjustment_for_outdoor(outdoor_mapping, outdoor)
        raw += adjustment
    return limit_position(raw, max_position), adjustment


HOME_ZONE_ENTITY_ID = "zone.home"
PRESENCE_HOME = "home"
PRESENCE_AWAY = "away"
SCHEDULE_COMFORT = "comfort"
SCHEDULE_ECO = "eco"
DEFAULT_WEEKDAY_COMFORT_START = time(9, 0)
DEFAULT_WEEKEND_COMFORT_START = time(7, 0)
DEFAULT_WEEKDAY_COMFORT_END = time(22, 0)
DEFAULT_WEEKEND_COMFORT_END = time(22, 0)
_UNKNOWN_PERSON = frozenset({"unknown", "unavailable", ""})


def person_at_home(state: str | None, in_zones: list[str] | None) -> bool | None:
    """Return whether this person is inside the home zone.

    ``None`` means the location is missing, unknown, or unavailable. A zone
    list is the geofence: ``zone.home`` in that list means home, including
    when the person is in a smaller zone inside the house. Without a zone
    list, the state ``home`` means home.
    """
    if state is None or state in _UNKNOWN_PERSON:
        return None
    if in_zones is None:
        return state == PRESENCE_HOME
    return HOME_ZONE_ENTITY_ID in in_zones


def parse_clock(value: object, default: time) -> time:
    """Return a clock time from a config value, or ``default``."""
    if isinstance(value, time):
        return value.replace(microsecond=0)
    if isinstance(value, str):
        text = value.strip()
        for fmt in ("%H:%M:%S", "%H:%M"):
            try:
                return datetime.strptime(text, fmt).time()
            except ValueError:
                continue
        return default
    if isinstance(value, dict):
        try:
            return time(
                int(value.get("hour", value.get("hours", 0))),
                int(value.get("minute", value.get("minutes", 0))),
                int(value.get("second", value.get("seconds", 0))),
            )
        except (TypeError, ValueError):
            return default
    return default


def comfort_window_open(moment: datetime | time, start: time, end: time) -> bool:
    """Return True while one day's comfort window is open.

    Equal start and end means comfort rules apply all day. A window that
    crosses midnight still counts. The end clock belongs to the eco hours:
    22:00 closes a window that opened that morning.
    """
    clock = _as_clock(moment)
    start_clock = _as_clock(start)
    end_clock = _as_clock(end)
    if start_clock == end_clock:
        return True
    if start_clock < end_clock:
        return start_clock <= clock < end_clock
    return clock >= start_clock or clock < end_clock


def comfort_period_active(
    moment: datetime,
    weekday_start: time,
    weekend_start: time,
    weekday_end: time,
    weekend_end: time,
) -> bool:
    """Return True during the comfort hours for this weekday or weekend."""
    return comfort_window_open(
        moment,
        _clock_for_day(moment, weekday_start, weekend_start),
        _clock_for_day(moment, weekday_end, weekend_end),
    )


def next_schedule_change(
    now: datetime,
    weekday_start: time,
    weekend_start: time,
    weekday_end: time,
    weekend_end: time,
) -> datetime | None:
    """Return the next local time a comfort window opens or closes.

    ``None`` means every upcoming day has matching start and end clocks, so
    there is no boundary to wait for.
    """
    for offset in range(8):
        day = now + timedelta(days=offset)
        start_clock = _clock_for_day(day, weekday_start, weekend_start)
        end_clock = _clock_for_day(day, weekday_end, weekend_end)
        if start_clock == end_clock:
            continue
        upcoming: list[datetime] = []
        for clock in (start_clock, end_clock):
            candidate = day.replace(
                hour=clock.hour,
                minute=clock.minute,
                second=clock.second,
                microsecond=0,
            )
            if candidate > now:
                upcoming.append(candidate)
        if upcoming:
            return min(upcoming)
    return None


def _clock_for_day(moment: datetime, weekday: time, weekend: time) -> time:
    """Return the weekend clock on Saturday and Sunday, otherwise the weekday one."""
    if moment.weekday() >= 5:
        return _as_clock(weekend)
    return _as_clock(weekday)


def _as_clock(value: datetime | time) -> time:
    """Drop the date and timezone, leaving the clock time."""
    return time(value.hour, value.minute, value.second)


def auto_setpoint(
    people: list[tuple[str | None, list[str] | None]] | None,
    *,
    comfort: float,
    eco: float,
    comfort_period: bool,
) -> tuple[float | None, str | None]:
    """Return the auto target and whether anyone is home.

    Outside the comfort hours the target is eco, including when someone is
    home. During those hours, anyone home selects comfort and every known
    person away selects eco. Unknown people during the comfort hours keep
    the current target. ``people`` is ``None`` when nobody was selected:
    the house counts as occupied, so the schedule uses comfort by day and
    eco at night.
    """
    presence = PRESENCE_HOME if people is None else _presence(people)
    if not comfort_period:
        return eco, presence
    if people is None or presence == PRESENCE_HOME:
        return comfort, presence
    if presence == PRESENCE_AWAY:
        return eco, presence
    return None, None


def _presence(
    people: list[tuple[str | None, list[str] | None]],
) -> str | None:
    """Return home when anyone is home, away when every known person is out."""
    known = False
    for state, zones in people:
        at_home = person_at_home(state, zones)
        if at_home is None:
            continue
        known = True
        if at_home:
            return PRESENCE_HOME
    if not known:
        return None
    return PRESENCE_AWAY


def another_step_owed(
    *,
    command: int,
    calculated: int | None,
    difference: float | None,
    deadband: float,
    max_position: float,
    tolerance: float,
    manual: bool = False,
    hvac_off: bool = False,
) -> bool:
    """Return True when a later cycle should open the valve further.

    Opening continues only while the room is below the deadband and the
    command is still short of the curve, or of the safety ceiling when that
    is lower. A held, manual, or stopped valve does not keep stepping.
    """
    if hvac_off or manual:
        return False
    if difference is None or difference <= deadband:
        return False
    if calculated is None:
        return False
    limit = calculated
    if max_position < OPEN_POSITION:
        limit = min(calculated, int(max_position))
    return limit - command > tolerance


def economy_command(
    desired: int,
    *,
    difference: float,
    previous: int | None,
    deadband: float,
    max_increase: float,
    holding: int,
) -> int:
    """Return the opening to send before the safety ceiling.

    At or above the target, move straight to ``desired``. Inside the deadband
    below the target, keep ``previous``, or ``holding`` when the valve has no
    position yet. Further below, step up by at most ``max_increase`` points
    and step down to ``desired`` in one move.
    """
    if difference <= 0:
        return desired
    if deadband > 0 and difference <= deadband:
        if previous is None:
            return holding
        return previous

    start = holding if previous is None else previous
    if desired > start:
        allowance = max(0.0, float(max_increase))
        return to_cover_percent(min(float(desired), float(start) + allowance))
    return desired


def valve_positions(
    mapping: Mapping[float, float],
    *,
    current: float | None,
    target: float | None,
    emergency: float | None,
    hvac_off: bool,
    manual: bool,
    manual_position: float,
    outdoor: float | None,
    outdoor_mapping: Mapping[float, float] | None,
    max_position: float | None,
    previous: int | None = None,
    deadband: float = DEFAULT_TEMPERATURE_DEADBAND,
    max_increase: float = DEFAULT_MAX_POSITION_INCREASE,
) -> tuple[int, int, float | None, float | None]:
    """Return ``(command, calculated, difference, adjustment)``.

    ``calculated`` is the curve after the outdoor trim, clamped to 0–100.
    It keeps climbing past the safety ceiling so the unmet opening stays
    visible. ``command`` is what the valve is sent: the curve, then the
    deadband and the slow open, then the ceiling. When the indoor curve is
    already closed, the command is closed too: a positive outdoor offset is
    not sent on its own. Manual holds its position under the ceiling. Off
    commands the lowest mapped position.
    """
    indoor, difference = cover_position(
        mapping,
        current=current,
        target=target,
        emergency=emergency,
        hvac_off=False,
    )
    calculated, adjustment = apply_outdoor_and_limit(
        indoor,
        outdoor=outdoor,
        outdoor_mapping=outdoor_mapping,
        max_position=None,
    )
    if manual and not hvac_off:
        command = limit_position(manual_position, max_position)
    elif hvac_off:
        closed, _difference = cover_position(
            mapping,
            current=current,
            target=target,
            emergency=emergency,
            hvac_off=True,
        )
        command = limit_position(closed, max_position)
    elif indoor == CLOSED_POSITION:
        command = limit_position(CLOSED_POSITION, max_position)
    elif difference is None:
        command = limit_position(calculated, max_position)
    else:
        at_target, _ignored = apply_outdoor_and_limit(
            to_cover_percent(position_for_difference(mapping, 0.0)),
            outdoor=outdoor,
            outdoor_mapping=outdoor_mapping,
            max_position=None,
        )
        shaped = economy_command(
            calculated,
            difference=difference,
            previous=previous,
            deadband=deadband,
            max_increase=max_increase,
            holding=at_target,
        )
        command = limit_position(shaped, max_position)
    return command, calculated, difference, adjustment


def to_cover_percent(position: float) -> int:
    """Clamp to 0–100 and round half up to a whole percent."""
    if not math.isfinite(position):
        raise InvalidPositionMapping("Cover position is not a finite number")
    clamped = min(float(OPEN_POSITION), max(float(CLOSED_POSITION), float(position)))
    return int(Decimal(str(clamped)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _parse_mapping(
    raw: Mapping[Any, Any],
    *,
    minimum: float,
    maximum: float,
    value_label: str,
) -> dict[float, float]:
    if not isinstance(raw, Mapping) or len(raw) == 0:
        raise InvalidPositionMapping("Mapping is empty")

    parsed: dict[float, float] = {}
    for key, value in raw.items():
        temperature = _number(key, "temperature")
        mapped = _number(value, value_label)
        if not minimum <= mapped <= maximum:
            raise InvalidPositionMapping(
                f"{value_label} {mapped} is outside {minimum}–{maximum}"
            )
        if temperature in parsed:
            raise InvalidPositionMapping(f"Duplicate temperature {temperature}")
        parsed[temperature] = mapped
    return parsed


def _number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise InvalidPositionMapping(f"{label} must be a number")
    try:
        number = float(value)
    except ValueError as err:
        raise InvalidPositionMapping(f"{label} must be a number") from err
    if not math.isfinite(number):
        raise InvalidPositionMapping(f"{label} must be a finite number")
    return number
