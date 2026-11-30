from datetime import UTC, date, datetime, timedelta

from app.readings.router import calendar
from app.readings.rules import calendar_day


def test_traditional_mansion_sequence_across_lunar_leap_month_and_year():
    order = "角亢氐房心尾箕斗牛女虚危室壁奎娄胃昴毕觜参井鬼柳星张翼轸"
    luminaries = "木金土日月火水"
    groups = ("东方青龙", "北方玄武", "西方白虎", "南方朱雀")

    # The civil-date phase follows Lunar's table. Compare the order and weekday
    # assignments against 二十八宿配日 in 欽定協紀辨方書.
    start = date(2023, 3, 21)
    for index in range(700):
        info = calendar_day(start + timedelta(days=index))["mansion"]
        position = (order.index("室") + index) % len(order)
        assert info["name"] == order[position]
        assert info["group"] == groups[position // 7]
        assert info["luminary"] == luminaries[position % 7]
        assert info["basis"] == "traditional_civil_day_v1"

    # Hong Kong Observatory's 2023 almanac places leap month 2 on March 22.
    leap_start = calendar_day(date(2023, 3, 22))
    assert leap_start["lunar"]["leap_month"]
    assert (leap_start["lunar"]["month"], leap_start["lunar"]["day"]) == (2, 1)
    assert leap_start["mansion"]["name"] == "壁"


def test_calendar_mansion_follows_local_midnight_keeps_explicit_civil_date(monkeypatch):
    monkeypatch.setattr("app.readings.router.utc_now", lambda: datetime(2024, 12, 31, 16, tzinfo=UTC))
    shanghai = calendar(timezone="Asia/Shanghai")
    utc = calendar(timezone="UTC")
    assert (shanghai["date"], shanghai["mansion"]["name"]) == ("2025-01-01", "参")
    assert (utc["date"], utc["mansion"]["name"]) == ("2024-12-31", "觜")
    assert calendar(day=date(2024, 12, 31), timezone="Asia/Shanghai")["mansion"] == utc["mansion"]
