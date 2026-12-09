import argparse
import datetime
import io
import json
import math
import re
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

USER_AGENT = "skyblock-npc-locations/1.0 (+https://github.com/SreerajSK990/skyblock-npc-locations)"
WIKI_API = "https://hypixelskyblock.minecraft.wiki/api.php"
WIKI_PAGE = "https://hypixelskyblock.minecraft.wiki/w/"
SKYHANNI = "https://raw.githubusercontent.com/SkyHanniStudios/SkyHanni-REPO/main/constants/"
SKYHANNI_TREE = "https://api.github.com/repos/SkyHanniStudios/SkyHanni-REPO/git/trees/main?recursive=1"
NEU_ZIP = "https://github.com/NotEnoughUpdates/NotEnoughUpdates-REPO/archive/refs/heads/master.zip"
FORMAT = 1
DISAGREE_BLOCKS = 8
MIN_KEEP_SHARE = 0.85

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "data" / "npcs.json"
REPORT = ROOT / "data" / "report.md"
TRAVEL = ROOT / "travel.json"


def fetch(url, binary=False):
    for attempt in range(4):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=90) as response:
                body = response.read()
                return body if binary else body.decode("utf-8")
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2 + attempt * 3)


def fetch_json(url):
    return json.loads(fetch(url))


def wiki(params):
    params = dict(params, format="json", formatversion="2")
    data = fetch_json(WIKI_API + "?" + urllib.parse.urlencode(params))
    time.sleep(0.5)
    return data


def wiki_pages(titles):
    pages = {}
    for start in range(0, len(titles), 50):
        batch = titles[start:start + 50]
        data = wiki(dict(action="query", prop="revisions", rvprop="content|timestamp", rvslots="main",
                         redirects=1, titles="|".join(batch)))
        query = data["query"]
        aliases = {item["to"]: item["from"] for item in query.get("redirects", []) + query.get("normalized", [])}
        for page in query["pages"]:
            if "revisions" not in page:
                continue
            revision = page["revisions"][0]
            entry = (revision["slots"]["main"]["content"], revision["timestamp"])
            pages[page["title"]] = entry
            original = page["title"]
            while original in aliases:
                original = aliases[original]
                pages[original] = entry
    return pages


def embedded_titles(template):
    titles, cont = [], {}
    while True:
        data = wiki(dict(action="query", list="embeddedin", eititle=template, einamespace=0, eilimit=500, **cont))
        titles += [page["title"] for page in data["query"]["embeddedin"]]
        if "continue" not in data:
            return titles
        cont = data["continue"]


def infobox(text, kind):
    start = text.find("{{Infobox/" + kind)
    if start < 0:
        return ""
    depth, index = 0, start
    while index < len(text) - 1:
        pair = text[index:index + 2]
        if pair == "{{":
            depth += 1
            index += 2
        elif pair == "}}":
            depth -= 1
            index += 2
            if depth == 0:
                return text[start:index]
        else:
            index += 1
    return text[start:]


def field(box, name):
    match = re.search(r"^\s*\|\s*" + name + r"\s*=\s*(.*?)\s*$", box, re.M)
    return match.group(1) if match else ""


def number(text):
    match = re.search(r"-?\d+(?:\.\d+)?", text or "")
    return float(match.group()) if match else None


def link_target(text):
    match = re.search(r"\[\[([^\]|#]+)", text or "") or re.search(r"\{\{\s*zone\s*\|([^}|]+)", text or "", re.I)
    if match:
        return match.group(1).strip()
    plain = re.sub(r"<[^>]+>|\{\{[^}]*\}\}", "", text or "").strip()
    return plain.split("\n")[0].strip() or None


def plain(text):
    return re.sub(r"\s+", " ", re.sub(r"§.", "", text or "")).strip()


def match_key(name):
    name = plain(name).lower()
    name = re.sub(r"\s*\((?:rift )?npc\)$", "", name)
    return re.sub(r"[^a-z0-9]+", " ", name).strip()


def display_name(name):
    return re.sub(r"\s*\((?:Rift )?NPC\)$", "", plain(name))


def wiki_name(title):
    return re.sub(r"\s*\([^)]*\)$", "", title).strip()


def block(value):
    return math.floor(value)


class Islands:

    def __init__(self, skyhanni_types, travel):
        self.by_skyhanni = {}
        self.names = {}
        self.aliases = {}
        for key, island in skyhanni_types.items():
            api = island.get("api_name")
            if not api:
                continue
            self.by_skyhanni[key] = api
            self.names.setdefault(api, island["name"])
            self.aliases[island["name"].lower()] = api
        self.names.update(travel.get("islandNames", {}))
        for api, names in travel.get("islandAliases", {}).items():
            for name in names:
                self.aliases[name.lower()] = api

    def api(self, skyhanni_key):
        return self.by_skyhanni.get(skyhanni_key)

    def named(self, title):
        return self.aliases.get((title or "").lower())


def load_skyhanni(islands_holder):
    types = fetch_json(SKYHANNI + "misc/IslandType.json")["islands"]
    tree = fetch_json(SKYHANNI_TREE)["tree"]
    files = [entry["path"].rsplit("/", 1)[1] for entry in tree if entry["path"].startswith("constants/island_graphs/")]
    graphs = {name[:-5]: fetch_json(SKYHANNI + "island_graphs/" + name) for name in files}
    return types, graphs


def position(node):
    x, y, z = (float(part) for part in node["Position"].split(":"))
    return x, y, z


def from_skyhanni(graphs, islands, npcs, pads, warps, problems):
    for key, graph in graphs.items():
        island = islands.api(key)
        if not island:
            problems.append(f"SkyHanni island {key} has no Mod API id, skipped")
            continue
        for node in graph.values():
            tags = node.get("Tags", [])
            name = node.get("Name")
            if not name:
                continue
            x, y, z = position(node)
            if "npc" in tags:
                npcs.add(name, island, x, y, z, "skyhanni")
            if "jump_pad" in tags:
                target = islands.api(name)
                if target and target != "dynamic":
                    pads.append(dict(island=island, to=target, x=block(x), y=block(y), z=block(z), source="skyhanni"))
            if "warp" in tags and name.startswith("/"):
                command = re.sub(r"^warp\s+", "", name.lstrip("/").strip(), flags=re.I).lower()
                if any(warp["command"] == command for warp in warps):
                    continue
                warps.append(dict(command=command, island=island, x=block(x), y=block(y), z=block(z), source="skyhanni"))


class NpcIndex:

    def __init__(self):
        self.groups = {}
        self.conflicts = []

    def add(self, name, island, x, y, z, source, zone="", wiki="", edited=""):
        copies = self.groups.setdefault((match_key(name), island), [])
        nearest = min(copies, key=lambda entry: math.dist((entry["x"], entry["z"]), (x, z)), default=None)
        apart = math.dist((nearest["x"], nearest["z"]), (x, z)) if nearest else None
        same_source = nearest is not None and source in nearest["sources"]
        if nearest is None or (same_source and apart > DISAGREE_BLOCKS):
            copies.append(dict(name=display_name(name), island=island, zone=zone, x=block(x), y=block(y), z=block(z),
                               sources=[source], wiki=wiki))
            return True
        if source not in nearest["sources"]:
            nearest["sources"].append(source)
            if apart > DISAGREE_BLOCKS:
                self.conflicts.append((nearest["name"], island, nearest["sources"][0], source, round(apart)))
        nearest["zone"] = nearest["zone"] or zone
        nearest["wiki"] = nearest["wiki"] or wiki
        return False

    def entries(self):
        return [entry for copies in self.groups.values() for entry in copies]

    def find_name(self, name):
        key = match_key(name)
        return [entry for (entry_key, _), copies in self.groups.items() if entry_key == key for entry in copies]


def from_wiki(islands, npcs, problems):
    titles = embedded_titles("Template:Infobox/Character")
    pages = wiki_pages(titles)
    chain = {}
    pending = set()
    characters = []
    for title in titles:
        if title not in pages:
            continue
        text, edited = pages[title]
        box = infobox(text, "Character")
        x, y, z = number(field(box, "x")), number(field(box, "y")), number(field(box, "z"))
        location = link_target(field(box, "location"))
        if x is None or z is None:
            continue
        characters.append((title, x, y if y is not None else 70, z, location, edited))
        if location:
            pending.add(location)
    for _ in range(6):
        unknown = sorted(place for place in pending if place not in chain and not islands.named(place))
        if not unknown:
            break
        pages_found = wiki_pages(unknown)
        pending = set()
        for place in unknown:
            text = pages_found.get(place, ("", ""))[0]
            box = infobox(text, "Location") or infobox(text, "Island") or infobox(text, "Zone")
            parent = link_target(field(box, "location")) if box else None
            chain[place] = parent
            if parent:
                pending.add(parent)

    def island_of(place, depth=0):
        if not place or depth > 8:
            return None
        found = islands.named(place)
        return found if found else island_of(chain.get(place), depth + 1)

    unresolved = {}
    added = 0
    for title, x, y, z, location, edited in characters:
        island = island_of(location)
        if not island:
            unresolved[location or "(no location)"] = unresolved.get(location or "(no location)", 0) + 1
            same = npcs.find_name(wiki_name(title))
            if len(same) == 1:
                same[0]["zone"] = same[0]["zone"] or (location or "")
                same[0]["wiki"] = same[0]["wiki"] or WIKI_PAGE + urllib.parse.quote(title.replace(" ", "_"))
            continue
        if npcs.add(wiki_name(title), island, x, y, z, "wiki", zone=location or "",
                    wiki=WIKI_PAGE + urllib.parse.quote(title.replace(" ", "_")), edited=edited):
            added += 1
    for place, count in sorted(unresolved.items(), key=lambda item: -item[1]):
        path, step = [], place
        while step and step not in path and len(path) < 8:
            path.append(step)
            step = chain.get(step)
        problems.append(f"Wiki location '{' > '.join(path)}' did not lead to a known island ({count} NPCs)")
    return len(characters), added


def from_neu(npcs, warps, problems):
    archive = zipfile.ZipFile(io.BytesIO(fetch(NEU_ZIP, binary=True)))
    added = 0
    for name in archive.namelist():
        if not (name.endswith("_NPC.json") and "/items/" in name):
            continue
        item = json.loads(archive.read(name).decode("utf-8"))
        if not all(key in item for key in ("x", "y", "z", "island")):
            continue
        wiki_link = next((link for link in item.get("info", []) if "/w/" in link), "")
        if npcs.add(item["displayname"], item["island"], item["x"], item["y"], item["z"], "neu", wiki=wiki_link):
            added += 1
    constants = next(name for name in archive.namelist() if name.endswith("constants/islands.json"))
    neu_islands = json.loads(archive.read(constants).decode("utf-8"))
    known = {warp["command"] for warp in warps}
    for warp in neu_islands.get("island_warps", []):
        if warp["warp"] not in known:
            warps.append(dict(command=warp["warp"], island=warp["mode"], x=block(warp["x"]), y=block(warp["y"]),
                              z=block(warp["z"]), source="neu"))
    return added


def build(previous_count):
    travel = json.loads(TRAVEL.read_text(encoding="utf-8")) if TRAVEL.exists() else {}
    problems = []
    types, graphs = load_skyhanni(None)
    islands = Islands(types, travel)
    npcs = NpcIndex()
    pads, warps = [], []
    from_skyhanni(graphs, islands, npcs, pads, warps, problems)
    skyhanni_count = len(npcs.entries())
    wiki_seen, wiki_added = from_wiki(islands, npcs, problems)
    neu_added = from_neu(npcs, warps, problems)
    for extra in travel.get("launchPads", []):
        pads.append(dict(extra, source="travel"))
    for extra in travel.get("warps", []):
        warps = [warp for warp in warps if warp["command"] != extra["command"]] + [dict(extra, source="travel")]
    removed = {match_key(name) for name in travel.get("removeNpcs", [])}
    entries = [entry for entry in npcs.entries() if match_key(entry["name"]) not in removed]
    for fix in travel.get("npcFixes", []):
        for entry in entries:
            if match_key(entry["name"]) == match_key(fix["name"]) and entry["island"] == fix["island"]:
                entry.update({key: value for key, value in fix.items() if key in ("x", "y", "z", "zone")})
                entry["sources"].append("travel")
    entries.sort(key=lambda entry: (entry["island"], entry["name"].lower()))
    used = {entry["island"] for entry in entries} | {pad["island"] for pad in pads} | {pad["to"] for pad in pads} | {
        warp["island"] for warp in warps}
    data = dict(
        format=FORMAT,
        built=datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat(),
        credits=[
            "Hypixel SkyBlock Wiki (CC BY-NC-SA 3.0) https://hypixelskyblock.minecraft.wiki",
            "SkyHanni repository (MIT) https://github.com/SkyHanniStudios/SkyHanni-REPO",
            "NotEnoughUpdates repository (MIT) https://github.com/NotEnoughUpdates/NotEnoughUpdates-REPO",
        ],
        islands=[dict(id=island, name=islands.names.get(island, island)) for island in sorted(used)],
        npcs=entries,
        launchPads=sorted(pads, key=lambda pad: (pad["island"], pad["to"])),
        warps=sorted(warps, key=lambda warp: warp["command"]),
    )
    if previous_count and len(entries) < previous_count * MIN_KEEP_SHARE:
        raise SystemExit(f"Refusing to publish: {len(entries)} NPCs, down from {previous_count}")
    report = [
        "# Build report", "",
        f"Built {data['built']}.", "",
        f"- NPCs: {len(entries)} (SkyHanni {skyhanni_count}, wiki added {wiki_added} of {wiki_seen} pages with coordinates, NEU added {neu_added})",
        f"- Launch pads: {len(pads)}",
        f"- Warps: {len(warps)}",
        f"- Islands: {len(data['islands'])}", "",
        "## Sources disagree by more than " + str(DISAGREE_BLOCKS) + " blocks", "",
    ]
    report += [f"- {name} ({island}): {first} vs {second}, {apart} blocks" for name, island, first, second, apart in npcs.conflicts] or ["- none"]
    report += ["", "## Notes", ""] + [f"- {problem}" for problem in problems] or ["- none"]
    return data, "\n".join(report) + "\n"


def compact(data):
    lines = ["{"]
    keys = list(data)
    for index, key in enumerate(keys):
        value = data[key]
        end = "," if index < len(keys) - 1 else ""
        if isinstance(value, list):
            lines.append(f"  {json.dumps(key)}: [")
            lines += [f"    {json.dumps(item, ensure_ascii=False)}{',' if position < len(value) - 1 else ''}"
                      for position, item in enumerate(value)]
            lines.append(f"  ]{end}")
        else:
            lines.append(f"  {json.dumps(key)}: {json.dumps(value, ensure_ascii=False)}{end}")
    lines.append("}")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    previous = 0
    if OUTPUT.exists():
        previous = len(json.loads(OUTPUT.read_text(encoding="utf-8")).get("npcs", []))
    data, report = build(previous)
    if args.check:
        print(report)
        return
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(compact(data), encoding="utf-8")
    REPORT.write_text(report, encoding="utf-8")
    print(report.split("## Sources")[0])


if __name__ == "__main__":
    sys.exit(main())
