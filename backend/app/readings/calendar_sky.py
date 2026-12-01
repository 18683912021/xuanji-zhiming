from calendar import monthrange
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from itertools import combinations

from app.readings.astro import ASPECTS, PLANETS, SIGN_IDS, julian_day, planetary_position, zodiac_frame
from app.readings.astro_transit import aspect_offsets, bisect_zero, crossing_times
from app.readings.rules import signs


def motion_turns(read, points: list[float]):
    for left, right in zip(points, points[1:]):
        speed_left, speed_right = read(left)[1], read(right)[1]
        if speed_left * speed_right < 0 or (speed_left == 0 and speed_right != 0):
            exact = left if speed_left == 0 else bisect_zero(lambda moment: read(moment)[1], left, right)
            yield exact, speed_right


def split_motion(points: list[float], turns):
    return sorted(set(points).union(moment for moment, _ in turns))


@lru_cache(maxsize=96)
def sky_events_utc(year: int, month: int) -> tuple[tuple[datetime, str, str, str], ...]:
    start = datetime(year, month, 1, tzinfo=UTC)
    end = start + timedelta(days=monthrange(year, month)[1])
    first, last = julian_day(start), julian_day(end)
    # Include the rounding boundary on both sides, then assign each event to its UTC month.
    margin = 1 / 86400
    count = (end - start).days * 12
    points = [first - margin, *(first + index / 12 for index in range(count + 1)), last + margin]

    @lru_cache(maxsize=1024)
    def frame(instant: float):
        return zodiac_frame(instant, False)

    @lru_cache(maxsize=12000)
    def read_body(body: str, instant: float):
        return planetary_position(body, instant, *frame(instant))

    items = {}

    def add(moment, kind, key, title):
        instant = start + timedelta(days=moment - first, microseconds=500_000)
        instant = instant.replace(microsecond=0)
        if start <= instant < end:
            items[(instant, kind, key)] = (instant, kind, key, title)

    for body, title in PLANETS.items():
        def read(moment: float):
            return read_body(body, moment)

        turns = list(motion_turns(read, points))
        split = split_motion(points, turns)
        for moment, speed in turns:
            direction = 'retrograde' if speed < 0 else 'direct'
            add(moment, 'station', f'{body.lower()}-{direction}', title + ('转逆行' if speed < 0 else '恢复顺行'))
        for index in range(12):
            for moment in crossing_times(read, index * 30, split):
                speed = read(moment)[1]
                if abs(speed) < 1e-7:
                    continue
                sign = SIGN_IDS[(index if speed >= 0 else index - 1) % 12]
                add(moment, 'ingress', f'{body.lower()}-{sign}', title + '进入' + signs[sign]['name'])

    for a, b in combinations(PLANETS, 2):
        def relative(moment: float):
            first_body, second_body = read_body(a, moment), read_body(b, moment)
            return (first_body[0] - second_body[0]) % 360, first_body[1] - second_body[1]

        split = split_motion(points, motion_turns(relative, points))
        for angle, label in ASPECTS:
            # Principal solar/lunar phases already provide the Sun–Moon quarter and opposition events.
            if {a, b} == {'SUN', 'MOON'} and angle in (0, 90, 180):
                continue
            for offset in aspect_offsets(angle):
                for moment in crossing_times(relative, offset, split):
                    add(moment, 'aspect', f'{a.lower()}-{b.lower()}-{angle}', f'{PLANETS[a]}{label}{PLANETS[b]}')
    return tuple(items[key] for key in sorted(items))
