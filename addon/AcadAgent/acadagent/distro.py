"""distro - which Linux distribution this is, and its install commands (R1460).

Stdlib only. Nothing here runs a command: the strings are shown to the
person and copied, never executed by the app (they need sudo, which the
app never runs).

    info = read_os_release()            # {"ID": "ubuntu", "NAME": "Ubuntu", ...}
    package_manager(info)               # "apt"
    install_command("bubblewrap")       # "sudo apt install bubblewrap"

The manager is found from ID, then from each word of ID_LIKE, so a
derivative (CachyOS: ID=cachyos ID_LIKE=arch) gets its parent's command.
An unknown distribution gets "" and the caller shows no command.
"""
import os

#: os-release files, in the order the spec (os-release(5)) reads them.
#: $ATECH_OS_RELEASE (a test fixture) goes first.
OS_RELEASE_PATHS = ("/etc/os-release", "/usr/lib/os-release")
ENV = "ATECH_OS_RELEASE"

_MANAGERS = (
    ("apt", ("debian", "ubuntu", "linuxmint", "pop", "elementary", "zorin",
             "raspbian")),
    ("dnf", ("fedora", "rhel", "centos", "rocky", "almalinux", "nobara")),
    ("pacman", ("arch", "manjaro", "endeavouros", "cachyos", "garuda")),
    ("zypper", ("opensuse", "opensuse-tumbleweed", "opensuse-leap", "suse",
                "sles")),
    ("apk", ("alpine",)),
)
_BY_ID = {i: mgr for mgr, ids in _MANAGERS for i in ids}

PACKAGES = {
    "bubblewrap": {"apt": "sudo apt install bubblewrap",
                   "dnf": "sudo dnf install bubblewrap",
                   "pacman": "sudo pacman -S bubblewrap",
                   "zypper": "sudo zypper install bubblewrap",
                   "apk": "sudo apk add bubblewrap"},
    "fuse3": {"apt": "sudo apt install fuse3",
              "dnf": "sudo dnf install fuse3",
              "pacman": "sudo pacman -S fuse3",
              "zypper": "sudo zypper install fuse3",
              "apk": "sudo apk add fuse3"},
    # The Claude Code installer is fetched with curl (SPEC-packaging 7.5).
    "curl": {"apt": "sudo apt install curl",
             "dnf": "sudo dnf install curl",
             "pacman": "sudo pacman -S curl",
             "zypper": "sudo zypper install curl",
             "apk": "sudo apk add curl"},
}


def parse_os_release(text):
    """KEY=value lines as a dict. Quotes ('...' or "...") are removed,
    backslash escapes inside double quotes are undone, comments and blank
    lines are skipped, and a line without "=" is ignored."""
    out = {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        if not key or not key.replace("_", "").isalnum():
            continue
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            q, val = val[0], val[1:-1]
            if q == '"':
                for esc in ("\\\\", '\\"', "\\$", "\\`"):
                    val = val.replace(esc, esc[1])
        out[key] = val
    return out


def read_os_release(path=None):
    """The parsed os-release file: `path`, else $ATECH_OS_RELEASE, else
    /etc/os-release, else /usr/lib/os-release. {} when none can be read."""
    cands = [path] if path else [os.environ.get(ENV)] + list(OS_RELEASE_PATHS)
    for cand in cands:
        if not cand:
            continue
        try:
            with open(cand, encoding="utf-8", errors="replace") as fh:
                return parse_os_release(fh.read())
        except OSError:
            continue
    return {}


def package_manager(info):
    """"apt" | "dnf" | "pacman" | "zypper" | "apk" | "" for os-release
    data `info`: ID first, then each word of ID_LIKE in order."""
    info = info or {}
    words = [(info.get("ID") or "").strip().lower()]
    words += (info.get("ID_LIKE") or "").lower().split()
    for word in words:
        if word in _BY_ID:
            return _BY_ID[word]
    return ""


def install_command(package, info=None):
    """The command that installs `package` on this distribution (to show,
    never to run), or "" when the distribution or package is unknown.
    `info` None reads the os-release file."""
    if info is None:
        info = read_os_release()
    return PACKAGES.get(package, {}).get(package_manager(info), "")
