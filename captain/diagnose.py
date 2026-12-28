"""Recognises common failures in logs, compares settings files, and reads what a performance report says. Uses no AI and never runs anything."""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    what: str
    check: str
    line: str
    times: int


# (what it looks like, what it usually means, the first safe thing to check). Checks only look, they don't change anything.
KNOWN = tuple((re.compile(pattern, re.I), what, check) for pattern, what, check in (
    (r"oom.?kill|out of memory|cannot allocate memory|exit(?:ed)?(?: with)?(?: code)? 137|MemoryError", "it ran out of memory and was stopped", "`docker stats --no-stream` for what is using it, and the app's memory limit"),
    (r"(?:address|port).{0,30}already (?:in use|allocated)|bind: address", "something else is already using that port", "`ss -ltnp` to see what has it"),
    (r"permission denied|EACCES|operation not permitted", "the app isn't allowed to read or write that file", "`ls -ln` on the folder, against the user ID the app runs as"),
    (r"no space left on device|ENOSPC|disk quota exceeded", "the disk or its quota is full", "`df -h` and `zfs list`"),
    (r"no such host|name or service not known|temporary failure in name resolution|EAI_AGAIN|getaddrinfo", "a name couldn't be turned into an address, so it's DNS or the network", "`docker exec <app> getent hosts example.com`"),
    (r"connection refused|ECONNREFUSED", "nothing was listening at that address and port", "that the other app is running, and that the address isn't `localhost` from inside a container"),
    (r"pull access denied|manifest unknown|repository does not exist|unauthorized: authentication required", "the image name, its tag or the login is wrong", "the exact image name and tag on its registry page"),
    (r"toomanyrequests|rate limit|\b429\b", "a service is refusing more requests for now", "when the limit resets, before restarting anything"),
    (r"pool.{0,40}(?:degraded|faulted|unavail)|(?:degraded|faulted).{0,40}pool", "a storage pool has a problem disk", "`zpool status -v`, and that your backup is current, before touching a disk"),
    (r"checksum error|unrecoverable (?:read )?error|\bUNC\b.*\bata|I/O error", "a disk or its cable may be failing", "`zpool status -v` and `smartctl -a` for that disk"),
    (r"unhealthy|health ?check.{0,20}fail", "the app started but doesn't answer its own health check", "the lines just before this, which usually hold the real cause"),
    (r"restarting \(\d+\)|back-off restarting|crashloop", "it keeps crashing and being restarted", "the first error after the last start, not the last one"),
    (r"invalid compose|yaml:.*(?:line \d+|mapping)|mapping values are not allowed", "the YAML is laid out wrongly", "the spaces at the start of that line and the one above, with no tabs"),
    (r"ModuleNotFoundError|No module named|Cannot find module", "a package the program needs isn't installed", "its requirements file, and that it's the right Python or Node"),
    (r"Traceback \(most recent call last\)", "a Python program stopped on an error", "the last line of the traceback, which names the error"),
    (r"NullReferenceException|Object reference not set|NullPointerException", "the program used something that was never set", "the top line of the stack that is in your own code"),
    (r"SSL.{0,40}(?:verify failed|expired)|certificate has expired|x509", "a security certificate wasn't accepted", "that the clock is right, then the certificate's expiry date"),
    (r"0xc0000005|access violation", "a program touched memory it shouldn't, often an add-on or driver", "the faulting module's name in the same entry"),
    (r"DXGI_ERROR_DEVICE_(?:REMOVED|HUNG|RESET)|nvlddmkm|display driver.{0,30}(?:stopped|recovered)", "the graphics driver or card gave up", "temperatures, any overclock, and when the driver last changed"),
    (r"Faulting module name: *(?:coherentgt|coherentui)", "the sim's panels and web displays crashed", "the last EFB, toolbar or avionics add-on installed"),
    (r"WASM.{0,60}(?:exception|crash|error)", "an aircraft's or add-on's own code crashed", "which package is named, then its version against the sim's"),
    (r"SimConnect.{0,60}(?:exception|disconnect|failed)", "a program lost its link to the sim", "that the sim is past the menu, and that the program was started as the same user"),
    (r"VRAM|video memory.{0,30}(?:exceed|out|low)", "the graphics card's memory is full", "texture resolution first, before anything else"),
))


def examine(text: str, most: int = 5) -> list[Finding]:
    """The known failures in a log, in the order they first show up, since the first is usually the cause and the rest follow from it."""
    lines, found = text.splitlines(), []
    for pattern, what, check in KNOWN:
        hits = [(n, line) for n, line in enumerate(lines) if pattern.search(line)]
        if hits:
            found.append((hits[0][0], Finding(what, check, hits[0][1].strip()[:200], len(hits))))
    return [f for _, f in sorted(found, key=lambda item: item[0])][:most]


def report(findings: list[Finding]) -> str:
    return "\n".join(f"- {f.what} (seen {f.times} time{'s' if f.times != 1 else ''}, first: {f.line}). Look at: {f.check}" for f in findings)


SETTING = re.compile(r"^(?P<pad>\s*)(?:- )?[\"']?(?P<key>[\w.$/-]+)[\"']?\s*[:=]\s*(?P<value>.*?),?\s*$")


def settings_in(text: str) -> dict[str, str]:
    """Every setting in a YAML, INI, JSON or .env file, by its full path. Good enough to compare two versions of the same file."""
    found: dict[str, str] = {}
    levels: list[tuple[int, str]] = []
    section = ""
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith(("#", ";", "//")):
            continue
        header = re.fullmatch(r"\s*\[(.+)\]\s*", line)
        if header:
            section, levels = header[1], []
            continue
        match = SETTING.match(line)
        if not match:
            continue
        pad, key, value = len(match["pad"].expandtabs(4)), match["key"], match["value"].strip().strip("\"'")
        levels = [(p, k) for p, k in levels if p < pad]
        path = ".".join([*([section] if section else []), *(k for _, k in levels), key])
        if value in ("", "{", "[", "|", ">"):
            levels.append((pad, key))
        else:
            found[path] = value
    return found


def compare(first: str, second: str, most: int = 40) -> list[str]:
    a, b = settings_in(first), settings_in(second)
    rows = [f"{key}: {a[key]} -> {b[key]}" for key in a if key in b and a[key] != b[key]]
    rows += [f"{key}: only in the first ({a[key]})" for key in a if key not in b] + [f"{key}: only in the second ({b[key]})" for key in b if key not in a]
    return rows[:most]


def bottleneck(text: str) -> str:
    """Where a sim or game is being held back, from the usage figures somebody has given."""
    def used(name: str) -> float | None:
        match = re.search(rf"\b(?:{name})\b[^\d\n.;,]{{0,25}}(\d{{1,3}})\s?%", text, re.I) or re.search(rf"(\d{{1,3}})\s?%\s?(?:on )?(?:the )?(?:{name})\b", text, re.I)
        return float(match[1]) if match and float(match[1]) <= 100 else None
    gpu, cpu, memory = used("gpu|graphics(?: card)?"), used("cpu|processor"), used("ram|memory")
    if "mainthread" in text.lower().replace(" ", "") and re.search(r"limited by (?:the )?main ?thread", text, re.I):
        return "the sim itself says it's limited by the main thread, so one processor core is the limit. Lower traffic, terrain and object detail, not resolution"
    if memory is not None and memory >= 93:
        return f"memory is {memory:.0f}% full, so Windows is likely swapping to disk, which shows up as stutters"
    if gpu is not None and gpu >= 95:
        return f"the graphics card is at {gpu:.0f}%, so it is the limit. Resolution, clouds and shadows matter most"
    if gpu is not None and gpu < 85 and (cpu is not None or re.search(r"\bfps\b|stutter", text, re.I)):
        return f"the graphics card is only at {gpu:.0f}%, so it's waiting for the processor. Overall processor use can look low, because one busy core is enough to hold everything up"
    return ""


# Commands that can lose data or lock somebody out. He may explain them, but never without saying so first.
RISKY = re.compile(r"\brm\s+-\w*[rf]|\bmkfs|\bdd\s+if=|\bzfs\s+(?:destroy|rollback)|\bzpool\s+(?:destroy|labelclear|clear|offline|replace|import\s+-f)|\bdocker\s+(?:system|volume|image)\s+prune|\bdocker\s+(?:volume\s+)?rm\b|"
                   r"\bdocker\s+compose\s+down\s+.*-v|\bchmod\s+(?:-R\s+)?777|\bchown\s+-R|\bgit\s+(?:reset\s+--hard|push\s+.*(?:--force|-f\b)|clean\s+-\w*f)|\bDROP\s+(?:TABLE|DATABASE)|\bformat\s+[a-z]:|\breg\s+delete|\bdel\s+/[sq]|"
                   r"\bRemove-Item\b.*-Recurse|\bcurl\b[^\n|]*\|\s*(?:sudo\s+)?(?:ba)?sh\b|\biptables\s+-F|\bufw\s+disable|\bshutdown\b|\breboot\b", re.I)


def warning(answer: str) -> str:
    """Added by the program, so it can't be left out or talked away."""
    found = RISKY.search(answer)
    return f"-# Careful: `{found[0].strip()}` can delete things or cut you off. Check you have a backup and the right name before you run it. I can't run it for you." if found else ""
