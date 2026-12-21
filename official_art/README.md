# Official art packs

Approved Workshop designs live here as JSON pack files. One file per pack, for
example `community-01.json`:

```json
{
  "pack": "Community pack 1",
  "license": "CC-BY-4.0",
  "items": [
    {
      "kind": "gear",
      "name": "Bard's Lute",
      "artist": "Artist name",
      "credit_url": "https://example.com/artist",
      "slot": "weapon",
      "rarity": "uncommon",
      "color": "#a8743e",
      "accent": "#f9c076",
      "pixels": [[24, 18, "a"], [25, 19, "m"]]
    },
    {
      "kind": "look",
      "look_kind": "hair",
      "name": "Cloud Curls",
      "artist": "Artist name",
      "data": {"front": [[16, 4, "h"]], "back": []}
    }
  ]
}
```

- `kind` is `gear` or `look`.
- Looks use `look_kind`: `hair`, `beard` or `race`. Hair and beard data has
  `front` and `back`; race data also has `skins`, `accent`, `short` and
  `noEars`.
- Every item needs an `artist`. Include `license` at the pack or item level
  (official submissions are CC-BY 4.0).
- Game masters get these designs by clicking **Add starter pack** in Game
  master settings. Existing names are skipped, so packs can be added again
  safely after new files are deployed.
- Official designs show in the Workshop under **Official designs** with their
  artist credit and can't be edited or deleted in the app.

See `docs/SUBMISSIONS.md` for how designs are submitted and approved.
