"""What the assembly video says of the product: its name, one line under
it, and the accent colour of the captions - taken from the design itself,
with no question to anyone.

R1783: until then a Claude reply "directed" each video (a catchy title, a
tagline, one of nine themed worlds, what should glow and spin). The video
now shows the assembly as it was checked, on one stage, so there is
nothing left to direct - and no design is sent anywhere to make it.
"""
import stage
import timeline


def _hex(c):
    return "#%02x%02x%02x" % tuple(int(max(0, min(1, x)) * 255) for x in c[:3])


def accent(parts):
    """The most colourful body colour of the product, as #rrggbb, or None."""
    best, score = None, 0.18
    for p in parts:
        if p.get("kind") in ("board", "module", "cable"):
            continue
        c = p.get("color") or ()
        if len(c) < 3:
            continue
        s = max(c[:3]) - min(c[:3])
        if s > score and max(c[:3]) > 0.35:
            best, score = c, s
    return _hex(best) if best is not None else None


def defaults(context, parts):
    """{"title", "tagline", "summary", "accent", "hero_az", "source"}."""
    title = timeline.pretty(str(context.get("title") or "").strip() or "My design")
    mods = []
    for p in parts:
        if p.get("kind") == "module":
            n = p.get("name") or timeline.pretty(p.get("label"))
            if n not in mods:
                mods.append(n)
    n_parts = len([p for p in parts if p.get("kind") != "cable"])
    return {"title": title[:40], "tagline": "How it goes together",
            "summary": "%d part%s%s" % (
                n_parts, "" if n_parts == 1 else "s",
                ", %d Atech module%s" % (len(mods), "" if len(mods) == 1 else "s")
                if mods else ""),
            "accent": accent(parts) or _hex(stage.environment()["accent"]),
            "hero_az": 32, "source": "defaults"}
