import pytest

from captain import aero


def test_wind_sides_and_tailwind():
    assert "crosswind 20.0 kt from the right" in aero.wind(360, 20, 270)
    assert "crosswind 20.0 kt from the left" in aero.wind(180, 20, 270)
    assert "headwind 20.0 kt, no crosswind" in aero.wind(270, 20, 270)
    assert "TAILWIND 10.0 kt" in aero.wind(90, 10, 270)
    text = aero.wind(300, 20, 270, 30)
    assert "headwind 17.3 kt, crosswind 10.0 kt" in text and "headwind 26.0 kt, crosswind 15.0 kt" in text


def test_descent_matches_the_three_to_one_rule():
    text = aero.descent(35000, 3000, 450)
    assert "100.5 nm" in text and "2,388 ft/min" in text


def test_density_altitude_known_points():
    assert "Pressure altitude 0 ft, density altitude 0 ft, ISA+0" in aero.density_altitude(0, 1013.25, 15).replace("-0 ft", "0 ft")
    text = aero.density_altitude(5000, 1013.25, 35)      # textbook: about 8,500 to 8,700 ft
    value = int(text.split("density altitude ")[1].split(" ft")[0].replace(",", ""))
    assert 8300 < value < 8800
    assert aero.density_altitude(1000, 29.92, 20).split(" ft")[0] == aero.density_altitude(1000, 1013.21, 20).split(" ft")[0]


def test_speeds_against_published_tables():
    # Mach 0.78 at FL350 in ISA is about 450 kt TAS and 265 kt CAS.
    text = aero.speeds(altitude=35000, mach=0.78)
    assert "450 kt TAS" in text and ("264 kt CAS" in text or "265 kt CAS" in text or "266 kt CAS" in text)
    assert "250 kt CAS, 250 kt TAS" in aero.speeds(altitude=0, cas=250)
    assert "Mach 0.452, 250 kt CAS, 289 kt TAS" in aero.speeds(altitude=10000, cas=250)   # worked by hand


def test_cold_correction_matches_icao_table():
    # ICAO Doc 8168 table: 1,000 ft at -20 C is 140 ft, 2,000 ft at -30 C is 380 ft (rounded up).
    number = lambda t: int(t.split("about ")[1].split(" ft")[0].replace(",", ""))
    assert 135 <= number(aero.cold_correction(1000, -20)) <= 140
    assert 365 <= number(aero.cold_correction(2000, -30)) <= 380


def test_convert():
    assert "13,227.74 lb" in aero.convert(6000, "kg", "lb")
    assert "1013.2" in aero.convert(29.92, "inHg", "hPa").replace(",", "")
    assert aero.convert(-40, "C", "F").endswith("-40.0 F")
    with pytest.raises(aero.BadInput):
        aero.convert(1, "kg", "l")


def test_arithmetic_is_safe():
    assert aero.arithmetic("(5200 + 1100) / 2.4").endswith("2,625")
    for bad in ("__import__('os')", "9**9**9", "a+1", "(1).real", "1/0", "", "sqrt(-1)", "'a'*9", "[1]*9"):
        with pytest.raises(aero.BadInput):
            aero.arithmetic(bad)


def test_great_circle():
    distance, track = aero.great_circle(51.4706, -0.4619, 40.6398, -73.7789)   # Heathrow to JFK
    assert 2985 < distance < 3000 and 286 < track < 290
