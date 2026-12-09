# SkyBlock NPC locations

Island-aware NPC, launch pad and warp locations for Hypixel SkyBlock, used by the [Hypointer](https://github.com/SreerajSK990) mod for `/hylocate`.

The data is rebuilt every Monday by a GitHub Action, and whenever the builder or `travel.json` changes.

## Files

| File | What it is |
|---|---|
| `data/npcs.json` | The published data |
| `data/report.md` | What the last build found: counts, places where sources disagree, zones it could not place |
| `travel.json` | Hand-kept corrections: island names and aliases, extra launch pads or warps, NPC position fixes, NPCs to drop |
| `builder/build.py` | The builder. Python 3.11+, standard library only |

Fetch the latest data from jsDelivr:

```
https://cdn.jsdelivr.net/gh/SreerajSK990/skyblock-npc-locations@main/data/npcs.json
```

## Format

```json
{
  "format": 1,
  "built": "2026-12-09T18:36:47+00:00",
  "credits": ["..."],
  "islands": [{"id": "hub", "name": "Hub"}],
  "npcs": [{"name": "Banker", "island": "hub", "zone": "Bank", "x": -29, "y": 72, "z": -38,
            "sources": ["skyhanni", "wiki"], "wiki": "https://hypixelskyblock.minecraft.wiki/w/Banker"}],
  "launchPads": [{"island": "hub", "to": "combat_1", "x": -144, "y": 76, "z": -186, "source": "skyhanni"}],
  "warps": [{"command": "nether", "island": "crimson_isle", "x": -361, "y": 80, "z": -430, "source": "skyhanni"}]
}
```

- Island ids are the Hypixel Mod API `mode` names (`hub`, `mining_3`, `crimson_isle`...).
- An NPC that stands in several places on one island appears once per place.
- `format` only goes up when a change would break older readers. New fields can appear at any time, so readers should ignore fields they do not know.

## How it is built

1. **SkyHanni** island graphs give NPC positions, launch pads (with the island they send you to) and warp landing spots.
2. **The wiki** adds NPCs SkyHanni lacks, plus the zone name and wiki link. A zone is traced up through its parent locations to find the island.
3. **NotEnoughUpdates** fills whatever is still missing, including more warps.
4. `travel.json` corrections are applied last.

The build refuses to publish if the NPC count drops by more than 15%, which usually means a source was down.

## Fixing something

Edit `travel.json` and open a pull request:

```json
{
  "npcFixes": [{"name": "Jacob", "island": "hub", "x": 1, "y": 70, "z": 2}],
  "launchPads": [{"island": "hub", "to": "foraging_2", "x": 0, "y": 0, "z": 0}],
  "warps": [{"command": "galatea", "island": "foraging_2", "x": 0, "y": 0, "z": 0}],
  "removeNpcs": ["Some Old NPC"]
}
```

## Credits and license

- [Hypixel SkyBlock Wiki](https://hypixelskyblock.minecraft.wiki), CC BY-NC-SA 3.0
- [SkyHanni repository](https://github.com/SkyHanniStudios/SkyHanni-REPO), MIT
- [NotEnoughUpdates repository](https://github.com/NotEnoughUpdates/NotEnoughUpdates-REPO), MIT

Because it includes wiki content, `data/npcs.json` is shared under [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/): credit the sources above, do not sell it, and share changes under the same license. The builder code is MIT.

Not affiliated with Hypixel or Mojang.
