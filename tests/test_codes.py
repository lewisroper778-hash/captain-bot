import base64
import json

import pytest

from captain import codes
from captain.codes import BY_NAME, answer

KNOWN = {   # checked against published examples
    "Binary": ("Hi", "01001000 01101001"), "Hexadecimal": ("Hi!", "48 69 21"), "Base64": ("Hello, Dave", "SGVsbG8sIERhdmU="),
    "Base32": ("foobar", "MZXW6YTBOI======"), "Base58": ("Hello World!", "2NEpo7TZRRrLZSi2U"), "Base85": ("Man sure.", "9jqo^F*2M7/c~>"[:-2]),
    "ASCII decimal": ("Dave", "68 97 118 101"), "Octal": ("Dave", "104 141 166 145"), "Morse code": ("SOS DAVE", "... --- ... / -.. .- ...- ."),
    "NATO phonetic": ("BAW 9", "Bravo Alfa Whiskey / Niner"), "URL encoding": ("a b&c/é", "a%20b%26c%2F%C3%A9"), "HTML entities": ("<b>é & \"</b>", "&lt;b&gt;&#233; &amp; &quot;&lt;/b&gt;"),
    "Unicode escapes": ("Hé", "\\u0048\\u00E9"), "ROT13": ("Hello", "Uryyb"), "Atbash cipher": ("Hello", "Svool"),
}


@pytest.mark.parametrize("name", KNOWN)
def test_known_values_both_ways(name):
    plain, coded = KNOWN[name]
    code = BY_NAME[name]
    assert code.encode(plain, "") == coded
    assert code.decode(coded, "") == plain


@pytest.mark.parametrize("code", [c for c in codes.CODES if c.encode and c.name not in ("Morse code", "NATO phonetic")], ids=lambda c: c.name)
def test_everything_survives_a_round_trip(code):
    for text in ("Dave 😂 £5", "Zoë's A320", "x", "The quick brown fox 123!"):
        key = "3" if "Caesar" in code.name else "LEMON"
        coded = code.encode(text, key)
        if coded != text:                       # "x" has nothing in it for a web address to encode
            assert code.decode(coded, key) == text


def test_keyed_ciphers():
    assert BY_NAME["Vigenère cipher"].encode("ATTACKATDAWN", "LEMON") == "LXFOPVEFRNHR"
    assert "ATTACKATDAWN" in answer("decrypt vigenere with key LEMON: LXFOPVEFRNHR")
    assert "ATTACKATDAWN" in answer("decode vigenere lemon: LXFOPVEFRNHR")
    assert "needs a key" in answer("decode vigenere: LXFOPVEFRNHR")
    assert "Khoor Gdyh" in answer("encode Hello Dave in caesar cipher with a shift of 3")
    assert "Hello Dave" in answer("decode caesar shift 3: Khoor Gdyh")
    guessed = answer("decode caesar: phhw ph dw wkh uxqzdb")
    assert "meet me at the runway" in guessed and "shift of 3" in guessed


@pytest.mark.parametrize("ask,expect", [
    ("decode this binary: 01000100 01100001 01110110 01100101", "Dave"), ("can you decode this hex 44 61 76 65", "Dave"), ("binary to text: 0100010001100001", "Da"),
    ("decode base 64 RGF2ZQ==", "Dave"), ("what's Dave in morse code?", "-.. .- ...- ."), ("encode Dave in base64", "RGF2ZQ=="), ("please convert Dave to hexadecimal", "44 61 76 65"),
    ("spell EGCC in the nato alphabet", "Echo Golf Charlie Charlie"), ("say G-ABCD in phonetic", "Golf - Alfa Bravo Charlie Delta"), ("base32 encode: foobar", "MZXW6YTBOI"),
    ("text to octal: Dave", "104 141"), ("convert 255 to hex", "`FF`"), ("convert 10 to binary", "`1010`"), ("decode %48%65%6C%6C%6F", "Hello"), ("decode &lt;hi&gt;", "<hi>"),
    ("decode Uryyb gurer Qnir, ubj ner lbh", "Hello there Dave, how are you"), ("decode 68 97 118 101", "Dave"), ("decode: 104 141 166 145", "Dave"), ("decode ... --- ...", "SOS"),
    ("unicode decode: \\u0044\\u0061", "Da"), ("decode U+0044 U+0061 U+0076", "Dav"), ("decode this from binary", None), ("decode MZXW6YTBOI======", "foobar"),
    ("decode 2NEpo7TZRRrLZSi2U", "Hello World!"),
])
def test_ways_of_asking(ask, expect):
    reply = answer(ask)
    assert (expect is None and reply == codes.SEND) or expect in reply, reply


def test_replying_to_a_coded_message():
    assert "Dave" in answer("decode this", "RGF2ZSBpcyBhIGxlZ2VuZA==")
    assert "Dave" in answer("decode that hex for me please", "44 61 76 65")
    assert "44 61" in answer("encode this in hex", "Dave")


def test_layers_are_peeled():
    inner = base64.b64encode(b"Dave is a legend").decode()
    reply = answer("decode " + inner.encode().hex())
    assert "Hexadecimal, then Base64" in reply and "Dave is a legend" in reply


def test_hashes_and_tokens():
    assert "MD5" in answer("what hash is this: 5d41402abc4b2a76b9719d911017c592")
    assert "SHA-256" in answer("identify this hash " + "a" * 64)
    assert "can't be decoded" in answer("decode 5d41402abc4b2a76b9719d911017c592")
    part = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    token = f"{part({'alg': 'HS256'})}.{part({'name': 'Dave', 'exp': 1700000000})}.c2lnbmF0dXJl"
    reply = answer("inspect this jwt: " + token)
    assert '"name": "Dave"' in reply and "(expired)" in reply and "delete your message" in reply and "c2lnbmF0dXJl" not in reply


@pytest.mark.parametrize("text", [
    "...", "ok then", "27 09 23", "121 118 130", "A320 A321 A330", "EGCC EGLL", "20261228", "why is the pack off", "----", "PMDG737", "FL350", "BAW123 to EGLL",
    "decode this METAR: EGCC 280320Z 27014KT 9999 BKN017 10/08 Q1015", "translate good morning to French", "what's the weather in Spain", "convert 6000 kg to lb",
    "what's the difference in ILS and RNAV", "RunwayThreshold", "Whiskey tonight?", "delta is late", "say hello to Harry", "what's new in MSFS", "abcdefgh", "deadbeef",
    "put the gear down", "turn left at the hold", "read that back", "FenixSimA320", "write it in English", "decode the overhead panel for me",
])
def test_ordinary_chat_is_left_alone(text):
    assert answer(text) is None, answer(text)


def test_bad_input_is_explained_and_never_crashes():
    assert "eights" in answer("decode binary 0100100")
    assert "pairs" in answer("decode hex 486")
    for kind in (c.name for c in codes.CODES):
        for junk in ("", "😂", "\x00", "%%%", "=" * 9, "a" * 2999, "9" * 2999, "\\", "```", "<~~>", "...---..." * 50):
            assert isinstance(codes.decode(BY_NAME[kind], junk, "k"), str) and isinstance(codes.encode(BY_NAME[kind], junk, "k"), str)
            answer(f"decode {kind}: {junk}")
            answer("decode " + junk)
            answer(junk)
    assert "```\n```" not in answer("encode ```x``` in rot13")[7:-3]
