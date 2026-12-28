"""Codes and ciphers, both ways. Done in code so that the answer is exact, instant and uses no AI."""
from __future__ import annotations

import base64
import binascii
import datetime as dt
import html
import json
import re
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass

LONGEST = 3000
SHOWN = 1700
SEND = "Send me the text to work on, or reply to the message it's in."


class Wrong(ValueError):
    """The message is for the person who sent the code."""


# ---------------------------------------------------------------- the codes
MORSE = {
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.", "G": "--.", "H": "....", "I": "..", "J": ".---", "K": "-.-", "L": ".-..",
    "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.", "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-",
    "Y": "-.--", "Z": "--..", "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-", "5": ".....", "6": "-....", "7": "--...",
    "8": "---..", "9": "----.", ".": ".-.-.-", ",": "--..--", "?": "..--..", "'": ".----.", "!": "-.-.--", "/": "-..-.", "(": "-.--.", ")": "-.--.-",
    "&": ".-...", ":": "---...", ";": "-.-.-.", "=": "-...-", "+": ".-.-.", "-": "-....-", "_": "..--.-", '"': ".-..-.", "@": ".--.-."}
MORSE_BACK = {v: k for k, v in MORSE.items()}
NATO = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", """Alfa Bravo Charlie Delta Echo Foxtrot Golf Hotel India Juliett Kilo Lima Mike November Oscar
    Papa Quebec Romeo Sierra Tango Uniform Victor Whiskey X-ray Yankee Zulu Zero One Two Three Four Five Six Seven Eight Niner""".split()))
NATO_BACK = {re.sub(r"\W", "", v).lower(): k for k, v in NATO.items()}
NATO_BACK |= {"alpha": "A", "juliet": "J", "whisky": "W", "nine": "9", "tree": "3", "fower": "4", "fife": "5", "wun": "1", "ait": "8", "decimal": ".", "point": ".", "dash": "-"}
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
COMMON = set("""the be to of and a in that have it for not on with he as you do at this but his by from they we say her she or an will my one all would there
their what so up out if about who get which go me when make can like time no just him know take people into year your good some could them see other than then now
look only come its over think also back after use two how our work first well way even new want because any these give day most us is are was were been has had did
hello hi hey dave test message secret code attack dawn meet help yes mate where here flight plane runway captain land fly ready love name please thanks world""".split())


def _bytes_text(data: bytes) -> str:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = ""
    if not text or not all(c.isprintable() or c in "\r\n\t" for c in text):
        raise Wrong("That decodes, but not to text. It could be a file, a hash or something encrypted.")
    return text


def _numbers(text: str, base: int, name: str) -> str:
    parts = re.findall(r"[^\s,;]+", text)
    try:
        values = [int(p, base) for p in parts]
    except ValueError:
        raise Wrong(f"That isn't all {name} numbers.") from None
    if not values:
        raise Wrong(SEND)
    if max(values) > 255:
        try:
            return "".join(map(chr, values))
        except (ValueError, OverflowError):
            raise Wrong("Those numbers are too big to be characters.") from None
    return _bytes_text(bytes(values))


def _binary(text: str) -> str:
    groups = text.split()
    if not groups or not all(re.fullmatch(r"[01]+", g) for g in groups):
        raise Wrong("Binary should only have 0s and 1s in it.")
    if len(groups) > 1 and all(len(g) <= 8 for g in groups):
        return _bytes_text(bytes(int(g, 2) for g in groups))
    bits = "".join(groups)
    if len(bits) % 8:
        raise Wrong(f"That's {len(bits)} digits, and binary text comes in eights, so one may be missing or extra. As a plain number it's {int(bits, 2):,}."
                    if len(bits) < 64 else f"That's {len(bits)} digits, and binary text comes in eights. Something's missing or extra.")
    return _bytes_text(int(bits, 2).to_bytes(len(bits) // 8, "big"))


def _hex(text: str) -> str:
    digits = re.sub(r"0x|\\x|[\s:,;-]", "", text, flags=re.I)
    if not re.fullmatch(r"[0-9a-f]+", digits, re.I):
        raise Wrong("Hexadecimal should only have 0 to 9 and A to F in it.")
    if len(digits) % 2:
        raise Wrong(f"Hexadecimal text comes in pairs, so one may be missing or extra. As a plain number it's {int(digits, 16):,}.")
    return _bytes_text(bytes.fromhex(digits))


def _base64(text: str) -> str:
    value = re.sub(r"\s", "", text).rstrip("=").replace("-", "+").replace("_", "/")
    if not value.isascii():
        raise Wrong("That isn't valid Base64. It only uses letters, numbers, + and /.")
    try:
        return _bytes_text(base64.b64decode(value + "=" * (-len(value) % 4), validate=True))
    except binascii.Error:
        raise Wrong("That isn't valid Base64. Check nothing got cut off.") from None


def _base32(text: str) -> str:
    value = re.sub(r"[\s-]", "", text).rstrip("=").upper()
    if not value.isascii():
        raise Wrong("That isn't valid Base32. It only uses A to Z and 2 to 7.")
    try:
        return _bytes_text(base64.b32decode(value + "=" * (-len(value) % 8)))
    except binascii.Error:
        raise Wrong("That isn't valid Base32. It only uses A to Z and 2 to 7.") from None


def _to58(data: bytes) -> str:
    number, out = int.from_bytes(data, "big"), ""
    while number:
        number, digit = divmod(number, 58)
        out = B58[digit] + out
    return "1" * (len(data) - len(data.lstrip(b"\0"))) + out


def _base58(text: str) -> str:
    number, value = 0, re.sub(r"\s", "", text)
    for char in value:
        if char not in B58:
            raise Wrong("That isn't valid Base58. It never uses 0, O, I or l.")
        number = number * 58 + B58.index(char)
    zeros = len(value) - len(value.lstrip("1"))
    return _bytes_text(b"\0" * zeros + number.to_bytes((number.bit_length() + 7) // 8, "big"))


def _base85(text: str) -> str:
    value = re.sub(r"\s", "", text).removeprefix("<~").removesuffix("~>")
    for attempt in (base64.a85decode, base64.b85decode):
        try:
            return _bytes_text(attempt(value.encode("ascii")))
        except (ValueError, UnicodeEncodeError):
            continue
    raise Wrong("I can't get text out of that as Base85.")


def _to_escapes(text: str) -> str:
    return "".join(f"\\u{ord(c):04X}" if ord(c) < 0x10000 else f"\\U{ord(c):08X}" for c in text)


def _escapes(text: str) -> str:
    found = 0

    def one(match: re.Match) -> str:
        nonlocal found
        found += 1
        value = int(next(g for g in match.groups() if g), 16)
        return chr(value) if value < 0x110000 else "\ufffd"

    if re.fullmatch(r"\s*(?:U\+[0-9a-f]{4,6}[\s,]*)+", text, re.I):
        out = re.sub(r"\s*U\+([0-9a-f]{4,6})[\s,]*", one, text, flags=re.I)
    else:
        out = re.sub(r"\\U([0-9a-fA-F]{8})|\\u\{([0-9a-fA-F]{1,6})\}|\\u([0-9a-fA-F]{4})|\\x([0-9a-fA-F]{2})|U\+([0-9a-fA-F]{4,6})", one, text)
    if not found:
        raise Wrong("There aren't any Unicode escapes in that. They look like \\u0048 or U+0048.")
    return out.encode("utf-16", "surrogatepass").decode("utf-16", "replace")       # joins split emoji back together


def _to_html(text: str) -> str:
    return "".join(c if c.isascii() else f"&#{ord(c)};" for c in html.escape(text))


def _html(text: str) -> str:
    out = html.unescape(text)
    if out == text:
        raise Wrong("There aren't any HTML entities in that. They look like &amp; or &#72;.")
    return out


def _url(text: str) -> str:
    if not re.search(r"%[0-9a-f]{2}|\+", text, re.I):
        raise Wrong("There's nothing URL-encoded in that. It looks like %20.")
    query = bool(re.search(r"\+", text)) and not re.search(r"\s", text)
    return urllib.parse.unquote_plus(text) if query else urllib.parse.unquote(text)


def _to_morse(text: str) -> str:
    words = [" ".join(MORSE[c] for c in word if c in MORSE) for word in text.upper().split()]
    out = " / ".join(w for w in words if w)
    if not out:
        raise Wrong("Morse only covers letters, numbers and basic punctuation.")
    return out


def _morse(text: str) -> str:
    text = re.sub(r"[·•∙⋅*]", ".", re.sub(r"[−–—_]", "-", text)).strip()
    if not re.fullmatch(r"[.\-/|\s]+", text):
        raise Wrong("Morse should only have dots, dashes, spaces and slashes in it.")
    words = re.split(r"\s*[/|]\s*|\s{3,}|\n", text)
    return " ".join("".join(MORSE_BACK.get(c, "\ufffd") for c in word.split()) for word in words if word.strip())


def _to_nato(text: str) -> str:
    out = " / ".join(" ".join(NATO.get(c, c) for c in word if c.isalnum() or c in ".-") for word in text.upper().split())
    if not out.strip(" /"):
        raise Wrong("There are no letters or numbers in that.")
    return out


def _nato(text: str) -> str:
    out = []
    for word in re.split(r"\s*[/|\n]\s*", text.strip()):
        letters = [NATO_BACK.get(re.sub(r"\W", "", w).lower()) for w in re.sub(r"x[\s-]ray", "xray", word, flags=re.I).split()]
        if None in letters:
            raise Wrong("Some of those words aren't in the phonetic alphabet.")
        out.append("".join(letters))
    return " ".join(out)


def _shift(text: str, by: int) -> str:
    return "".join(chr((ord(c) - base + by) % 26 + base) if (base := 65 if "A" <= c <= "Z" else 97 if "a" <= c <= "z" else 0) else c for c in text)


def _atbash(text: str) -> str:
    return "".join(chr(155 - ord(c)) if "A" <= c <= "Z" else chr(219 - ord(c)) if "a" <= c <= "z" else c for c in text)


def _vigenere(text: str, key: str, way: int) -> str:
    shifts = [ord(c) - 65 for c in re.sub(r"[^A-Z]", "", key.upper())]
    if not shifts:
        raise Wrong("Vigenère needs a key word. Try: decode vigenere with key LEMON: LXFOPV")
    out, at = [], 0
    for char in text:
        if char.isascii() and char.isalpha():
            out.append(_shift(char, way * shifts[at % len(shifts)]))
            at += 1
        else:
            out.append(char)
    return "".join(out)


def _shift_of(key: str) -> int | None:
    found = re.search(r"-?\d+", key or "")
    return int(found[0]) % 26 if found else None


def _englishness(text: str) -> float:
    words = re.findall(r"[a-z']+", text.lower())
    return sum(len(w) for w in words if w in COMMON) / max(1, sum(map(len, words)))


def _uncaesar(text: str, key: str) -> str:
    by = _shift_of(key)
    if by is not None:
        return _shift(text, -by)
    ranked = sorted(range(1, 26), key=lambda n: -_englishness(_shift(text, -n)))
    if _englishness(_shift(text, -ranked[0])) >= 0.4:
        return f"{_shift(text, -ranked[0])}\n(shift of {ranked[0]}, my best guess)"
    return "I can't tell which shift, so here they all are:\n" + "\n".join(f"{n:2}  {_shift(text, -n)[:60]}" for n in range(1, 26))


def _to_caesar(text: str, key: str) -> str:
    by = _shift_of(key)
    return _shift(text, 3 if by is None else by)


def _jwt(text: str) -> str:
    parts = re.sub(r"\s", "", re.sub(r"^\s*bearer\s+", "", text, flags=re.I)).split(".")
    try:
        if len(parts) != 3:
            raise ValueError
        header, body = (json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4))) for p in parts[:2])
        if not isinstance(header, dict) or not isinstance(body, dict):
            raise ValueError
    except (ValueError, binascii.Error):
        raise Wrong("That isn't a readable JWT. It should be three parts joined by dots, starting with eyJ.") from None
    lines = ["Header:  " + json.dumps(header, ensure_ascii=False), "Payload: " + json.dumps(body, ensure_ascii=False, indent=2)]
    now = dt.datetime.now(dt.timezone.utc)
    for field, name in (("iat", "Issued"), ("nbf", "Valid from"), ("exp", "Expires")):
        value = body.get(field)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 < value < 4e9:
            when = dt.datetime.fromtimestamp(value, dt.timezone.utc)
            lines.append(f"{name}: {when:%d %b %Y %H:%M} UTC" + (" (expired)" if field == "exp" and when < now else ""))
    return "\n".join(lines)


@dataclass(frozen=True)
class Code:
    name: str
    alias: str                                   # regular expression
    encode: Callable[[str, str], str] | None
    decode: Callable[[str, str], str]


def _plain(function: Callable[[str], str]) -> Callable[[str, str], str]:
    return lambda text, _key: function(text)


CODES = (
    Code("Binary", r"binary|bin", _plain(lambda t: " ".join(f"{b:08b}" for b in t.encode())), _plain(_binary)),
    Code("Hexadecimal", r"hexadecimal|hex", _plain(lambda t: t.encode().hex(" ").upper()), _plain(_hex)),
    Code("Base64", r"base[\s-]?64|b64", _plain(lambda t: base64.b64encode(t.encode()).decode()), _plain(_base64)),
    Code("Base32", r"base[\s-]?32|b32", _plain(lambda t: base64.b32encode(t.encode()).decode()), _plain(_base32)),
    Code("Base58", r"base[\s-]?58|b58", _plain(lambda t: _to58(t.encode())), _plain(_base58)),
    Code("Base85", r"base[\s-]?85|b85|ascii[\s-]?85", _plain(lambda t: base64.a85encode(t.encode()).decode()), _plain(_base85)),
    Code("ASCII decimal", r"(?:ascii|decimal)(?:\s+(?:ascii|decimal|codes?|numbers?))?", _plain(lambda t: " ".join(map(str, t.encode()))), _plain(lambda t: _numbers(t, 10, "decimal"))),
    Code("Octal", r"octal|oct", _plain(lambda t: " ".join(f"{b:03o}" for b in t.encode())), _plain(lambda t: _numbers(t, 8, "octal"))),
    Code("Morse code", r"morse(?:\s+code)?", _plain(_to_morse), _plain(_morse)),
    Code("NATO phonetic", r"(?:the\s+)?(?:nato|phonetics?|icao)(?:\s+(?:phonetics?|alphabet|spelling))*", _plain(_to_nato), _plain(_nato)),
    Code("URL encoding", r"(?:url|percent|uri)(?:[\s-]*(?:encoding|encoded|escaped?))?", _plain(lambda t: urllib.parse.quote(t, safe="")), _plain(_url)),
    Code("HTML entities", r"html(?:\s+(?:entit(?:y|ies)|encoding|escaped?))?", _plain(_to_html), _plain(_html)),
    Code("Unicode escapes", r"unicode(?:\s+(?:escapes?|escape\s+sequences?|sequences?|codes?|code\s*points?))?", _plain(_to_escapes), _plain(_escapes)),
    Code("ROT13", r"rot[\s-]?13", _plain(lambda t: _shift(t, 13)), _plain(lambda t: _shift(t, 13))),
    Code("Caesar cipher", r"c(?:ae|e)sar(?:\s+(?:cipher|cypher|shift))?", _to_caesar, _uncaesar),
    Code("Atbash cipher", r"atbash(?:\s+(?:cipher|cypher))?", _plain(_atbash), _plain(_atbash)),
    Code("Vigenère cipher", r"vigen[eè]re?(?:\s+(?:cipher|cypher))?", lambda t, k: _vigenere(t, k, 1), lambda t, k: _vigenere(t, k, -1)),
    Code("JWT", r"jwt(?:\s+token)?|json\s+web\s+token", None, _plain(_jwt)),
)
BY_NAME = {code.name: code for code in CODES}


def find(name: str) -> Code | None:
    name = re.sub(r"\s+", " ", str(name or "")).strip()
    return next((c for c in CODES if c.name.casefold() == name.casefold() or re.fullmatch(c.alias, name, re.I)), None)


# ---------------------------------------------------------------- presenting
def _strip(text: str) -> str:
    text = text.strip()
    fence = re.fullmatch(r"```(?:\w+\n)?\s*(.*?)\s*```", text, re.S)
    if fence:
        return fence[1]
    for left, right in ("``", '""', "''", "“”", "‘’"):
        if len(text) > 1 and text[0] == left and text[-1] == right:
            return text[1:-1].strip()
    return text


def _box(text: str) -> str:
    text = text if len(text) <= SHOWN else text[:SHOWN] + "\n(cut short)"
    # A zero-width space stops the content from closing the box early.
    return "```text\n" + text.replace("```", "`\u200b`\u200b`") + "\n```"


def decode(code: Code, text: str, key: str = "") -> str:
    text = _strip(text)
    if not text:
        return SEND
    if len(text) > LONGEST:
        return "That's too long for one go. Send it in smaller pieces."
    try:
        result = code.decode(text, key)
    except Wrong as error:
        return str(error)
    if code.name == "JWT":
        return (f"Here's what's inside that JWT:\n{_box(result)}\nI haven't checked its signature, so it could be faked. "
                "If it's a live one, delete your message, because anyone who has it may be able to sign in as you.")
    inner = unwrap(result, asked=False)
    if inner and code.name not in ("Caesar cipher",):
        return f"{code.name}, then {', then '.join(inner[0])}:\n{_box(inner[1])}"
    return f"{code.name} says:\n{_box(result)}"


def encode(code: Code, text: str, key: str = "") -> str:
    text = _strip(text)
    if not text:
        return SEND
    if code.encode is None:
        return "I can read JWTs but not make them, because they need a secret signing key."
    base = {"Binary": "b", "Hexadecimal": "X", "Octal": "o"}.get(code.name)
    try:
        if base and re.fullmatch(r"\d{1,15}", text):        # "convert 255 to hex" is about the number
            return f"The number {int(text):,} in {code.name.lower()} is `{int(text):{base}}`."
        if code.name == "ASCII decimal" and re.fullmatch(r"0x[0-9a-f]{1,12}", text, re.I):
            return f"`{text}` is {int(text, 16):,} in decimal."
        made = code.encode(text, key)
    except Wrong as error:
        return str(error)
    if len(made) > SHOWN:
        return "That comes out too long for one message. Send it in smaller pieces."
    name = code.name.lower() if code.name in ("Binary", "Hexadecimal", "Octal") else code.name
    extra = f" (shift of {_shift_of(key) if _shift_of(key) is not None else 3})" if code.name == "Caesar cipher" else ""
    return f"In {name}{extra}:\n{_box(made)}"


# ---------------------------------------------------------------- working out what something is
def _sensible(text: str) -> bool:
    """Reads like something a person wrote, not a lucky set of characters."""
    letters = sum(c.isalpha() for c in text)
    return letters >= 2 and sum(c.isalnum() or c in " .,!?'\"-:/\n" for c in text) / len(text) >= 0.8


def guess(text: str, asked: bool = True) -> tuple[Code, str] | None:
    """The likeliest code and its meaning. Much fussier when nobody asked, so that ordinary chat is left alone."""
    text = _strip(text)
    if not 4 <= len(text) <= LONGEST:
        return None
    groups, one = text.split(), not re.search(r"\s", text)
    tries: list[str] = []
    if re.fullmatch(r"(?:bearer\s+)?eyJ[\w-]+\.[\w-]+\.[\w-]*", text, re.I):
        tries.append("JWT")
    if re.fullmatch(r"[01\s]+", text) and (all(len(g) == 8 for g in groups) and (asked or len(groups) > 1) or one and len(text) >= 16 and len(text) % 8 == 0):
        tries.append("Binary")
    if re.fullmatch(r"[.\-/|\s·•−–—_]+", text) and len(groups) >= (1 if asked else 3) and len(set(re.sub(r"[\s/|]", "", text))) > 1:
        tries.append("Morse code")
    if len(groups) >= (2 if asked else 4) and all(re.sub(r"\W", "", g).lower() in NATO_BACK or g in "/|" for g in re.sub(r"x\s+ray", "xray", text, flags=re.I).split()):
        tries.append("NATO phonetic")
    if len(re.findall(r"\\u[0-9a-f]{4}|\\u\{|U\+[0-9a-f]{4}|\\x[0-9a-f]{2}", text, re.I)) >= (1 if asked else 3):
        tries.append("Unicode escapes")
    if re.search(r"&(?:#\d+|#x[0-9a-f]+|[a-z]{2,8});", text, re.I) and asked:
        tries.append("HTML entities")
    if re.search(r"%[0-9a-f]{2}", text, re.I) and asked and one:
        tries.append("URL encoding")
    if len(groups) > (2 if asked else 3) and all(re.fullmatch(r"(?:0x|\\x)?[0-9a-f]{2},?", g, re.I) for g in groups) \
            or one and re.fullmatch(r"(?:0x)?(?:[0-9a-f]{2}){4,}", text, re.I) and (asked or len(text) >= 10):
        tries.append("Hexadecimal")
    if asked and len(groups) > 2:
        if all(re.fullmatch(r"[0-7]{2,3},?", g) for g in groups):
            tries.append("Octal")
        if all(re.fullmatch(r"\d{2,3},?", g) for g in groups):
            tries.append("ASCII decimal")
    if one and re.fullmatch(r"[A-Z2-7]{8,}=*", text) and (asked or text.endswith("=") and re.search(r"\d", text)):
        tries.append("Base32")
    if one and len(text) >= 8 and re.fullmatch(r"[A-Za-z0-9+/_-]+={0,2}", text) and len(text.rstrip("=")) % 4 != 1 and (
            asked or re.search(r"[a-z]", text) and re.search(r"[A-Z]", text) and (text.endswith("=") or re.search(r"\d", text) or re.search(r"[a-z][A-Z].*[a-z][A-Z]", text))):
        tries.append("Base64")
    if asked and one and re.fullmatch(rf"[{B58}]{{6,}}", text):
        tries.append("Base58")
    if asked and one and len(text) >= 8 and re.search(r"[^A-Za-z0-9]", text):
        tries.append("Base85")
    for name in tries:
        try:
            result = BY_NAME[name].decode(text, "")
        except Wrong:
            continue
        if name in ("JWT", "HTML entities", "URL encoding", "Unicode escapes", "NATO phonetic") or name == "Morse code" and "\ufffd" not in result or _sensible(result):
            return BY_NAME[name], result
    if asked and len(re.findall(r"[a-z]", text, re.I)) >= 8 and _englishness(text) < 0.25:
        options = [(_englishness(_atbash(text)), "Atbash cipher", _atbash(text))] + [
            (_englishness(_shift(text, -n)), "ROT13" if n == 13 else "Caesar cipher", _shift(text, -n) + ("" if n == 13 else f"\n(shift of {n})")) for n in range(1, 26)]
        score, name, result = max(options)
        if score >= 0.45:
            return BY_NAME[name], result
    return None


def unwrap(text: str, asked: bool) -> tuple[list[str], str] | None:
    """Peel off up to five layers, for things that were encoded more than once."""
    names: list[str] = []
    for _ in range(5):
        found = guess(text, asked=asked and not names)
        if not found:
            break
        names.append(found[0].name)
        text = found[1]
        if found[0].name in ("JWT", "Caesar cipher", "ROT13", "Atbash cipher"):
            break
    return (names, text) if names else None


HASHES = ((r"\$2[aby]\$\d\d\$[./A-Za-z0-9]{53}", "bcrypt"), (r"\$argon2(?:id|i|d)\$.+", "Argon2"), (r"\$6\$.+", "SHA-512 crypt (Linux)"), (r"\$5\$.+", "SHA-256 crypt (Linux)"),
          (r"\$1\$.+", "MD5 crypt"), (r"[0-9a-f]{8}", "CRC-32"), (r"[0-9a-f]{32}", "MD5 (or NTLM, which looks the same)"), (r"[0-9a-f]{40}", "SHA-1"),
          (r"[0-9a-f]{56}", "SHA-224"), (r"[0-9a-f]{64}", "SHA-256 (SHA3-256 and BLAKE2s look the same)"), (r"[0-9a-f]{96}", "SHA-384"),
          (r"[0-9a-f]{128}", "SHA-512 (SHA3-512 and BLAKE2b look the same)"))


def hash_kind(text: str) -> str | None:
    text = _strip(text)
    return next((name for pattern, name in HASHES if re.fullmatch(pattern, text, re.I)), None)


# ---------------------------------------------------------------- understanding a request
KIND = "(?P<kind>" + "|".join(c.alias for c in CODES) + ")"
LEAD = r"(?:please\s+)?(?:(?:can|could|would|will)\s+(?:you|u|ya)\s+)?(?:please\s+)?"
KEY = r"(?:\s*,?\s*(?:(?:with|using|and)\s+)?(?:(?:a|the)\s+)?(?:key(?:word)?|password|shift)\s*(?:of|is|=|:)?\s*(?P<key>-?\w+)|\s+by\s+(?P<key2>-?\d+))?"
END = r"\s*(?:for\s+me)?\s*(?:please|pls)?\s*[:?,]?\s*"
THIS = re.compile(r"(?:this|that|it|the\s+following)?(?:\s+(?:message|text|code|one))?[\s?.!:]*", re.I)
DECODE = [
    re.compile(rf"{LEAD}(?:decode|decrypt|decipher|convert|translate|read|crack|inspect|unscramble)\s+(?:this|that|the\s+following|some)?\s*(?:from\s+)?(?:a\s+)?{KIND}\b(?:\s+(?:code|string|text|message|token))?"
               rf"(?:\s+(?:in)?to\s+(?:text|english|words|plain\s+text|letters))?{KEY}{END}(?P<body>.*)", re.I | re.S),
    re.compile(rf"{LEAD}(?:decode|decrypt|decipher|translate|convert)\s+(?P<body>.+?)\s+(?:from|as)\s+{KIND}{KEY}(?:\s+(?:in)?to\s+(?:text|english|words))?{END}", re.I | re.S),
    re.compile(rf"{LEAD}{KIND}\s+(?:to\s+(?:text|english|words)|decode){KEY}{END}(?P<body>.*)", re.I | re.S),
]
ENCODE = [
    re.compile(rf"{LEAD}(?:encode|encrypt|convert|translate|turn|put|write|say|spell|what(?:'?s|\s+is))\s+(?P<body>.+?)\s+(?:in|to|into|as|using|with)\s+(?:a\s+)?{KIND}{KEY}{END}", re.I | re.S),
    re.compile(rf"{LEAD}(?:encode|encrypt)\s+(?:this\s+)?(?:(?:in|to|into|as|using|with)\s+)?(?:a\s+)?{KIND}{KEY}{END}(?P<body>.*)", re.I | re.S),
    re.compile(rf"{LEAD}(?:text\s+to\s+{KIND}){KEY}{END}(?P<body>.*)", re.I | re.S),
    re.compile(rf"{LEAD}{KIND}\s+encode{KEY}{END}(?P<body>.*)", re.I | re.S),
]
DECODE_ANY = re.compile(rf"{LEAD}(?:decode|decipher|decrypt|crack|unscramble)\b(?:\s+(?:this|that|it|the\s+following))?{END}(?P<body>.*)", re.I | re.S)
HASH = re.compile(rf"{LEAD}(?:what|which)\s+(?:(?:kind|type|sort)\s+of\s+)?hash\s+(?:is\s+(?:this|that|it)|type\s+is\s+(?:this|that))\b{END}(?P<body>.*)"
                  rf"|{LEAD}identify\s+(?:this\s+|that\s+)?hash{END}(?P<body2>.*)", re.I | re.S)


def _body(text: str, quoted: str) -> str:
    return quoted if THIS.fullmatch(text.strip()) else text.strip()


def answer(text: str, quoted: str = "") -> str | None:
    """The reply to a request about codes, or None if it isn't one. `quoted` is the message being replied to."""
    text = text.strip()
    match = HASH.fullmatch(text)
    if match:
        body = _body(match["body"] or match["body2"] or "", quoted)
        kind = hash_kind(body)
        return (f"That looks like **{kind}**, going by its length and shape. A hash can't be turned back into the original." if kind
                else "I don't recognise that as a common hash." if body else SEND)
    for patterns, work in ((DECODE, decode), (ENCODE, encode)):
        for pattern in patterns:
            match = pattern.fullmatch(text)
            if match:
                code = find(match["kind"])
                body = _body(match["body"], quoted)
                if not code or re.search(r"\b(?:metar|taf|notam|atis)\b", body, re.I):
                    continue
                key = match["key"] or match["key2"] or ""
                if not key and code.name in ("Caesar cipher", "Vigenère cipher"):
                    # "decode caesar 3: ..." or "decode vigenere LEMON: ..."
                    extra = re.match(r"(-?\d{1,2}|[A-Za-z]{2,20})\s*:\s*(.+)", body, re.S)
                    if extra:
                        key, body = extra[1], extra[2]
                return work(code, body, key)
    match = DECODE_ANY.fullmatch(text)
    asked = bool(match)
    body = _body(match["body"], quoted) if match else text
    found = unwrap(body, asked)
    if found:
        names, result = found
        if names[-1] == "JWT":
            return decode(BY_NAME["JWT"], body)
        return f"{', then '.join(names)} says:\n{_box(result)}"
    if asked and (kind := hash_kind(body)):
        return f"That looks like a hash, probably **{kind}**. A hash can't be decoded back into the original."
    return None                                     # "decode this METAR" is a job for the captain
