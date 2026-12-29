"""Flight maths done in code, because language models are unreliable at arithmetic."""
from __future__ import annotations

import ast
import math
import re
import operator

P0 = 1013.25          # hPa
T0 = 288.15           # K
LAPSE = 0.0065        # K/m
R = 287.05287
G = 9.80665
GAMMA = 1.4
A0_KT = 661.4786      # speed of sound at ISA sea level
FT = 0.3048
TROPOPAUSE_M = 11000.0
NM_FT = 6076.115


class BadInput(ValueError):
    """The message is shown to the model so that it can correct the call."""


def _need(name: str, value, low: float, high: float) -> float:
    if value is None:
        raise BadInput(f"{name} is required")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise BadInput(f"{name} must be a number") from None
    if not math.isfinite(number) or not low <= number <= high:
        raise BadInput(f"{name} must be between {low:g} and {high:g}")
    return number


def wind(wind_direction=None, wind_speed=None, runway_heading=None, gust=None) -> str:
    direction = _need("wind_direction", wind_direction, 0, 360)
    speed = _need("wind_speed", wind_speed, 0, 250)
    heading = _need("runway_heading", runway_heading, 0, 360)
    angle = math.radians((direction - heading + 180) % 360 - 180)

    def parts(value: float) -> str:
        head, cross = value * math.cos(angle), value * math.sin(angle)
        along = f"headwind {head:.1f} kt" if head >= 0 else f"TAILWIND {-head:.1f} kt"
        side = "no crosswind" if abs(cross) < 0.05 else f"crosswind {abs(cross):.1f} kt from the {'right' if cross > 0 else 'left'}"
        return f"{along}, {side}"

    text = f"Wind {direction:03.0f}/{speed:g} on heading {heading:03.0f}: {parts(speed)}."
    if gust not in (None, "", 0):
        text += f" In the {_need('gust', gust, 0, 300):g} kt gust: {parts(float(gust))}."
    return text + " (METAR wind is true, tower/ATIS wind and runway headings are magnetic.)"


def descent(from_altitude=None, to_altitude=None, groundspeed=None, angle=None) -> str:
    top = _need("from_altitude", from_altitude, 0, 60000)
    bottom = _need("to_altitude", to_altitude, -1500, 60000)
    slope = math.radians(_need("angle", 3 if angle in (None, "", 0) else angle, 0.5, 10))
    if top <= bottom:
        raise BadInput("from_altitude must be higher than to_altitude")
    height = top - bottom
    distance = height / math.tan(slope) / NM_FT
    text = f"Losing {height:,.0f} ft on a {math.degrees(slope):g} degree path takes {distance:.1f} nm (no allowance for slowing down or wind)."
    if groundspeed not in (None, "", 0):
        gs = _need("groundspeed", groundspeed, 20, 900)
        rate = gs * NM_FT / 60 * math.tan(slope)
        text += f" At {gs:g} kt groundspeed that needs {rate:,.0f} ft/min and takes {distance / gs * 60:.1f} minutes."
    return text


_KNOTS, _DEGREES = r"(\d{1,3}) ?(?:kts?|knots?)\b", r"(\d{1,3}) ?(?:degrees?|degs?|°)"
_LEVEL = r"(?:fl ?(?P<{0}l>\d{{2,3}})\b|(?P<{0}f>\d{{1,3}}(?:,?\d{{3}})) ?(?:ft|feet)?\b|(?P<{0}k>\d{{1,2}}) ?k\b)"
_DOWN = re.compile(r"\b(?:top of descent|tod|start (?:my |the )?(?:descent|descending|down|(?:going|coming|heading) down)|begin (?:my |the )?(?:descent|descending)|come down|descend(?:ing)?|descent)\b", re.I)


def asked_in_words(text: str) -> str:
    """The answer to an everyday flying sum, worked out from the way somebody asked it: "crosswind for 30 degrees off at 20 knots", "top of descent from FL360 to 3000". '' if it isn't one.
    The online model calls the calculator for itself. The home model says that she'll use trigonometry, and then doesn't."""
    try:
        if re.search(r"\b(?:cross|head|tail) ?winds?\b", text, re.I):
            if (blowing := re.search(r"\b(\d{3}) ?(?:°|degrees?|deg)? ?(?:/|at|@) ?(\d{1,3})\b", text)) and (runway := re.search(r"\b(?:runway|rwy|rw|landing) ?(\d{1,2})[lrc]?\b", text, re.I)):
                return wind(blowing[1], blowing[2], int(runway[1]) * 10)
            if (off := re.search(_DEGREES, text, re.I)) and (speed := re.search(_KNOTS, text, re.I)) and int(off[1]) <= 180 and re.search(r"\boff\b|\bangle\b|\bfrom the (?:left|right|side)\b|\bto the runway\b", text, re.I):
                angle, blow = math.radians(int(off[1])), int(speed[1])
                along = blow * math.cos(angle)
                return f"{blow} kt from {off[1]} degrees off the nose is {blow * math.sin(angle):.0f} kt of crosswind and {abs(along):.0f} kt of {'headwind' if along >= -0.5 else 'tailwind'}."
        if _DOWN.search(text) and (levels := [m for m in re.finditer(_LEVEL.format("a"), text, re.I)]):
            height = lambda m: int(m["al"]) * 100 if m["al"] else int(m["ak"]) * 1000 if m["ak"] else int(m["af"].replace(",", ""))
            heights = [h for m in levels if (h := height(m)) >= 1000][:2]
            if heights and max(heights) >= 5000:
                top, bottom = max(heights), min(heights) if len(heights) > 1 else 0
                miles = (top - bottom) / 1000 * 3
                return (f"Three miles for every thousand feet, so {top:,} ft down to {bottom:,} ft is about {miles:.0f} nautical miles, plus about 10 to slow down. That's the usual three degrees." if bottom
                        else f"Three miles for every thousand feet you've got to lose, so {top:,} ft is about {miles:.0f} nautical miles out, plus about 10 to slow down, and less if the airport's high up. That's the usual three degrees.")
    except BadInput:
        pass
    return ""


def _pressure_at(altitude_m: float) -> float:
    """ISA pressure in hPa at a pressure altitude."""
    if altitude_m <= TROPOPAUSE_M:
        return P0 * (1 - LAPSE * altitude_m / T0) ** (G / (R * LAPSE))
    base = P0 * (1 - LAPSE * TROPOPAUSE_M / T0) ** (G / (R * LAPSE))
    return base * math.exp(-G * (altitude_m - TROPOPAUSE_M) / (R * (T0 - LAPSE * TROPOPAUSE_M)))


def _isa_temperature(altitude_m: float) -> float:
    return T0 - LAPSE * min(altitude_m, TROPOPAUSE_M)


def density_altitude(elevation=None, qnh=None, temperature=None) -> str:
    elev = _need("elevation", elevation, -1500, 20000)
    pressure = _need("qnh", qnh, 25, 1090)
    if pressure < 35:                       # inches of mercury
        pressure *= 33.8639
    pressure = _need("qnh", pressure, 870, 1090)
    kelvin = _need("temperature", temperature, -70, 60) + 273.15
    exponent = G / (R * LAPSE)
    station = pressure * (1 - LAPSE * elev * FT / T0) ** exponent
    pressure_alt = (T0 / LAPSE) * (1 - (station / P0) ** (1 / exponent)) / FT
    density = station * 100 / (R * kelvin)
    density_alt = (T0 / LAPSE) * (1 - (density / 1.225) ** (1 / (exponent - 1))) / FT
    deviation = kelvin - _isa_temperature(pressure_alt * FT)
    return (f"Pressure altitude {pressure_alt:,.0f} ft, density altitude {density_alt:,.0f} ft, "
            f"ISA{deviation:+.0f} (dry air, QNH {pressure:.0f} hPa).")


def speeds(altitude=None, cas=None, mach=None, tas=None, temperature=None, isa_deviation=None) -> str:
    alt = _need("altitude", altitude, -1500, 60000)
    given = [n for n, v in (("cas", cas), ("mach", mach), ("tas", tas)) if v not in (None, "", 0)]
    if len(given) != 1:
        raise BadInput("give exactly one of cas, mach or tas")
    pressure = _pressure_at(alt * FT)
    if temperature not in (None, ""):
        kelvin = _need("temperature", temperature, -95, 60) + 273.15
    else:
        kelvin = _isa_temperature(alt * FT) + _need("isa_deviation", isa_deviation or 0, -50, 50)
    sound = A0_KT * math.sqrt(kelvin / T0)
    if given[0] == "mach":
        m = _need("mach", mach, 0.05, 0.999)
    elif given[0] == "tas":
        m = _need("tas", tas, 20, 900) / sound
    else:
        c = _need("cas", cas, 20, 600)
        impact = P0 * ((1 + 0.2 * (c / A0_KT) ** 2) ** 3.5 - 1)
        m = math.sqrt(5 * ((impact / pressure + 1) ** (2 / 7) - 1))
    if m >= 1:
        raise BadInput("that is supersonic, which this calculation does not cover")
    impact = pressure * ((1 + 0.2 * m * m) ** 3.5 - 1)
    calibrated = A0_KT * math.sqrt(5 * ((impact / P0 + 1) ** (2 / 7) - 1))
    return (f"At {alt:,.0f} ft pressure altitude and {kelvin - 273.15:.0f} C: Mach {m:.3f}, "
            f"{calibrated:.0f} kt CAS, {m * sound:.0f} kt TAS.")


def cold_correction(height=None, temperature=None, elevation=None) -> str:
    """ICAO Doc 8168 accurate method, valid for heights above the altimeter source."""
    h = _need("height", height, 100, 10000)
    oat = _need("temperature", temperature, -60, 15)
    elev = _need("elevation", elevation or 0, -1500, 15000)
    lapse = 0.00198                          # K per ft
    sea_level_temp = oat + lapse * elev
    correction = h * (15 - sea_level_temp) / (273 + sea_level_temp - 0.5 * lapse * (h + elev))
    return (f"At {h:,.0f} ft above the airfield with {oat:g} C on the ground, add about {max(0, correction):,.0f} ft. "
            "Published approach charts may give their own correction rule, and ATC vectoring altitudes are often already corrected.")


UNITS = {
    "kg": ("mass", 1.0), "lb": ("mass", 0.45359237), "lbs": ("mass", 0.45359237), "t": ("mass", 1000.0), "tonnes": ("mass", 1000.0),
    "ft": ("length", 0.3048), "m": ("length", 1.0), "km": ("length", 1000.0), "nm": ("length", 1852.0), "sm": ("length", 1609.344),
    "kt": ("speed", 1852 / 3600), "kts": ("speed", 1852 / 3600), "mph": ("speed", 0.44704), "km/h": ("speed", 1 / 3.6), "kmh": ("speed", 1 / 3.6),
    "m/s": ("speed", 1.0), "ft/min": ("speed", 0.00508), "fpm": ("speed", 0.00508),
    "hpa": ("pressure", 1.0), "mb": ("pressure", 1.0), "inhg": ("pressure", 33.8639), "psi": ("pressure", 68.9476),
    "l": ("volume", 1.0), "usgal": ("volume", 3.785411784), "impgal": ("volume", 4.54609),
}


def convert(value=None, from_unit=None, to_unit=None) -> str:
    number = _need("value", value, -1e9, 1e9)
    a, b = (str(u or "").strip().lower().replace(" ", "") for u in (from_unit, to_unit))
    if {a, b} <= {"c", "f"} and a != b:
        result = number * 9 / 5 + 32 if a == "c" else (number - 32) * 5 / 9
        return f"{number:g} {a.upper()} = {result:.1f} {b.upper()}"
    if a not in UNITS or b not in UNITS:
        raise BadInput("units must be among: C, F, " + ", ".join(UNITS))
    if UNITS[a][0] != UNITS[b][0]:
        raise BadInput(f"{a} and {b} measure different things. For fuel volume to weight, use arithmetic with the density")
    result = number * UNITS[a][1] / UNITS[b][1]
    return f"{number:g} {from_unit} = {result:,.2f} {to_unit}"


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.USub: operator.neg, ast.UAdd: operator.pos, ast.Mod: operator.mod}
_FUNCS = {"sqrt": math.sqrt, "sin": lambda d: math.sin(math.radians(d)), "cos": lambda d: math.cos(math.radians(d)),
          "tan": lambda d: math.tan(math.radians(d)), "round": round, "abs": abs, "min": min, "max": max}


def arithmetic(expression=None) -> str:
    text = str(expression or "").replace("^", "**").replace("×", "*").replace("÷", "/").replace(",", "")
    if not text or len(text) > 200:
        raise BadInput("expression is required, up to 200 characters")

    def run(node):
        if isinstance(node, ast.Expression):
            return run(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](run(node.operand))
        if isinstance(node, ast.BinOp):
            left, right = run(node.left), run(node.right)
            if isinstance(node.op, ast.Pow):
                if abs(right) > 10 or abs(left) > 1e6:
                    raise BadInput("that power is too large")
                return left ** right
            if type(node.op) in _OPS:
                return _OPS[type(node.op)](left, right)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS and not node.keywords:
            return _FUNCS[node.func.id](*(run(a) for a in node.args))
        raise BadInput("only numbers, + - * / % ^, brackets, sqrt, sin, cos, tan (degrees), round, abs, min and max work here")

    try:
        result = run(ast.parse(text, mode="eval"))
        result = float(result)
    except BadInput:
        raise
    except (SyntaxError, TypeError, ValueError, ZeroDivisionError, OverflowError, RecursionError, MemoryError):
        raise BadInput("that sum doesn't work out, check the expression") from None
    if not math.isfinite(result):
        raise BadInput("the result isn't a real number")
    return f"{expression} = {result:,.4f}".rstrip("0").rstrip(".")


def great_circle(lat1: float, lon1: float, lat2: float, lon2: float) -> tuple[float, float]:
    """Distance in nautical miles and initial true track."""
    p1, p2, dl = math.radians(lat1), math.radians(lat2), math.radians(lon2 - lon1)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    distance = 2 * 3440.065 * math.asin(min(1, math.sqrt(a)))
    track = math.degrees(math.atan2(math.sin(dl) * math.cos(p2),
                                    math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)))
    return distance, track % 360


OPERATIONS = {
    "wind": wind, "descent": descent, "density_altitude": density_altitude, "speeds": speeds,
    "cold_correction": cold_correction, "convert": convert, "arithmetic": arithmetic,
}
