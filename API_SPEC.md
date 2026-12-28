# Habit Hero API

Every endpoint takes and returns JSON. Errors come back as `{"error": "..."}`
with a 4xx status: 400 for bad input, 401 when you are not signed in, 403 when
you are signed in but not allowed.

Sign in, then send the token as `Authorization: Bearer <token>`.

POST responses may include an `events` list. Each event is something worth
celebrating that happened during that request, and the web app shows it as a
`new_item.txt` moment:

| `type`   | When |
|----------|------|
| `loot`   | A quest, habit day, workout or goal dropped gear or a rare pet |
| `chest`  | A level-up chest opened |
| `trophy` | A habit trophy was earned or upgraded (also pays a small bonus) |
| `bonus`  | The trophy bonus itself |
| `pet`    | An egg hatched, or a new pet arrived |
| `stage`  | A pet grew up |

## Setup and sign-in

`GET /api/setup` returns `{needs_setup}`. It is true until the first account exists.

`POST /api/players` with no players yet creates the first game master.
Body: `{name, pin? | password?, party_name, starter_pack?}`. Later calls need a game master.
Pass `starter_pack: true` to load the starter pack (21 habits, 14 weekly quest
templates, 17 bounties, 12 rewards, 10 armory items and pre-drawn Workshop
gear, hair, beards and races) in the same request; the reply includes a
`starter_pack` summary.

`POST /api/login` body `{name, pin? | password?, device?}` returns
`{token, player_id, is_gm, parties}`. Five failures lock that name for ten
minutes. A game master resetting the PIN lifts the lock.

`POST /api/logout` ends the session.

`GET /api/me` returns the signed-in player with level, stats, class and look.

## Game state

`GET /api/payload` returns everything the web app needs:
`me, players, parties, quests, habits, goals, rewards, armory, ledger,
pending, settings, inventory, pets, trophies, catalog, pet_lines, pet_rules, boss, games, messages, messages_unread, push`.
Each hero's `week` includes `habit_amounts` and `pending_habit_amounts` keyed
by habit id for amount habits. `pet_rules` is `{brush_bond: 2, trick_stars: 3}`.
Game masters see every party they run. Other players see their own party.

## Players and parties (game master)

- `POST /api/players` `{id?, name, party_id, is_kid, pin? | password?, color?}`
- `POST /api/player/delete` `{player_id}`
- `POST /api/parties` `{id?, name}`
- `POST /api/character` `{player_id?, cls?, color?, look?}`: any player can edit their own hero

`look` keys (all optional; unknown keys are dropped, bad values are a 400):
`race` human, elf, halfling or catfolk; `body` m or f; `hairStyle` short, long,
ponytail, bun, curly, spiky or mohawk; `beardStyle` none, short or full; `outfit` tunic,
robe or plate; colors `hair, eyes, beard, skin, c1, c2` as `#rrggbb`. An empty
`c1` means the outfit follows the hero color.

## Quests

- `POST /api/quest` `{id?, title, diff, stat, repeats?, party_id?, assigned_to: [ids], template?}` (game master). `template: true` with nobody assigned keeps it as an unassigned weekly quest template: off the bounty board and off heroes' sheets until someone is assigned.
- `POST /api/quest/done` `{quest_id, player_id, date?}`
- `POST /api/quest/undo` `{done_id}`
- `POST /api/quest/delete` `{quest_id}` (game master)
- Quests take `bounty: true` for a one-off job anyone can do: repeats becomes 1, it is open to everyone, and the first finished entry claims it (`claimed_by`, `claimed_on` in the payload). Undoing that entry reopens it.
- `POST /api/quest/bounty` `{quest_id}` (game master). Posts an unassigned template on the bounty board, open to anyone. It becomes a one-off bounty and stops being a template.
- `POST /api/quest/hide` `{quest_id, hidden}` (game master). Puts a seasonal quest away (`hidden: true`) or brings it back. A hidden quest keeps its history, leaves the bounty board and the dashboard, and cannot be completed.

`diff` is `easy`, `medium`, `hard` or `epic`. `stat` is one of
`STR CON DEX INT WIS CHA`. A past `date` is allowed inside the backlog window;
kids' backlog entries wait for approval when that setting is on.

## Habits

- `POST /api/habit` `{id?, title, stat, week_aim, count_mode?, unit?, target?, trophy_title?, party_id?, assigned_to: [ids], template?, diff?}` (game master). `diff` is `easy`, `medium` or `hard`; it only sets the wait after a player picks the habit, never the XP. `count_mode` is `tick` (once a day, the default) or `amount` (counts a number such as minutes or pages; sends `unit` and a weekly `target`). `template: true` with nobody assigned keeps it off every sheet and on the "Pick a new habit" list.
- `POST /api/habit/tick` `{habit_id, player_id, date?}`: ticks a once-a-day habit. Every tick pays 5 XP and 1 gold. Ticking an already ticked day is refused; undo the entry instead.
- `POST /api/habit/log` `{habit_id, player_id, amount, date?}`: logs an amount toward an `amount` habit. Pays 1 XP per 3 units, up to 60 XP a day (180 units), and the week's total counts toward the weekly target. Reaching the target pays +50 XP and +10 gold and counts as a trophy week. Returns `{ledger_id, pending, xp, gold, credited, bonus}`.
- Once a week, habit entries (ticks or amount logs) on 5 different days pay a +5 gold bonus.
- `POST /api/habit/delete` `{habit_id}` (game master)
- `POST /api/habit/pick` `{habit_id}`: ask to add a habit template to your own sheet. Kids wait for a game master; anyone else gets it at once. Refused while a request is open or during the wait after the last added habit.
- `POST /api/habit/pick/cancel` `{}`: take back your open request.
- `POST /api/habit/pick/ok` and `POST /api/habit/pick/notyet` `{pick_id}` (game master). The wait starts on the day of the yes; a "not yet" starts none.
- Payload: `habit_ideas` (templates you don't have yet), `habit_pick` `{waiting, next_on, waits}` and, for game masters, `habit_requests`. The template stays on the list after a pick, and heroes who pick the same one share a habit.

## Goals

- `POST /api/goal` `{id?, title, size, stat, player_id}`. The payload's `goal_ideas` lists ready-made ones (`{title, stat, size}`).
- `POST /api/goal/progress` `{goal_id, amount}`
- `POST /api/goal/ok` and `POST /api/goal/notyet` `{goal_id}` (game master)
- `POST /api/goal/delete` `{goal_id}`

## Fitness

Fitness is now the hero's "Active minutes" amount habit (unit `minutes`, default weekly target 150). These older endpoints still work and map to that habit:

- `POST /api/fit/log` `{player_id, minutes, date?}`
- `POST /api/fit/undo` `{done_id | log_id}`
- `POST /api/fit/target` `{player_id, target | minutes}`

## Rewards

- `POST /api/reward` `{id?, title, price, party_id?}` (game master)
- `POST /api/reward/delete` `{reward_id}` (game master)
- `POST /api/reward/redeem` `{reward_id, player_id}`
- `POST /api/reward/approve` and `POST /api/reward/deny` `{ledger_id}` (game master)

## Gear and the armory

- `POST /api/equip` `{inventory_id, equip}`
- `POST /api/armory` `{id?, item_key, price?, party_id?}` (game master): price defaults from the catalog
- `POST /api/armory/delete` `{reward_id}` (game master)
- `POST /api/armory/buy` `{armory_id, player_id?}`

Gear is cosmetic. It never changes XP, gold or stats.

## Pets

- `POST /api/pet/feed` `{pet_id}`: uses one treat
- `POST /api/pet/play` `{pet_id}`: once a day
- `POST /api/pet/brush` `{pet_id}`: rub off the mud splats for +2 Bond once per local day. Refused for eggs, stable (not active) pets and pets already brushed today; costs no treat and changes no other meter. Records `pets.last_brush`. Returns the updated pet.
- `POST /api/pet/practice` `{pet_id, trick}`: spend 1 treat on one finished trick practice, once per pet per local day. Tricks are learned in order: `highfive` (High-five), `spin` (Spin), then `bow` (Bow), 3 practice stars each. Every check runs before the treat is spent, so a refused practice costs nothing: eggs, stable pets, unknown tricks, a trick that is not the current one, an already-learned trick, already practiced today, all three tricks learned, or no treats are 400 and change nothing. On success it deducts 1 treat, adds 1 practice (the 3rd star sets `learned`), records `pets.last_practice` and returns the updated pet. Tricks give no XP, gold, stats or Bond.
- `POST /api/pet/active` `{pet_id}`
- `POST /api/pet/rename` `{pet_id, name}`
- `POST /api/pet/drawing` `{player_id, image, name?, line?}` (game master, when drawing pets are on): `image` is a PNG, JPEG or WebP data URL
- `POST /api/game/play` `{game, score}`: record a finished pet mini game round (no approval needed).

Each pet in the payload includes `brushed_today`, `practiced_today` and `tricks`:
`[{id, name, pattern, bubble, practices, learned}]` in trick order for that pet.
Trick progress is stored per pet in `pet_tricks` (`pet_id, trick, practices, learned`);
`pets.last_brush` and `pets.last_practice` hold the daily timestamps. The arrow
pattern is a client-side copy-along routine (the server records only the
completed practice, like a mini-game score).

## Pet mini games

Snack trail (`snack_trail`: a garden shaped to the screen, about 130 cells inside one row of
hedge), Castle crossing (`road_crossing`: 11 rows, 9 to 15 wide, three tries a round) and
Paddle play (`paddle_play`: matches to 3 points until the cat wins one, score = matches won in a row) are built.
Games play full screen inside `HH.gameFrame` (`static/gameframe.js`): the top bar, the
handheld console look with its cross pad for touch, W A S D and arrow keys, and the menu before, between and during
rounds. Its header comment lists what a new game gives it and gets back.

- `GET /api/payload` includes `games`: `{enabled, plays_per_day, plays_left,
  played_today, gold_on, gold_reward, list: [{id, name, blurb, goal, goal_text,
  unit, max_score, built, best, gold_today, plays_left, tired}]}` for the signed-in
  player only. Rounds are counted per game: each game's `plays_left` is its own, and the
  top-level `plays_left` and `played_today` add the games up. `gold_today` (also at the
  top level) is true once any game has paid today. `tired` is the line to show when a
  game's rounds are used up, such as "Sproutle is tired of Snack trail today. Try Castle
  crossing!", or `""`.
- `POST /api/game/play` `{game, score}` validates the game (unknown or unbuilt games
  and scores that are not whole numbers in `0..max_score` are 400), enforces
  `game_plays_per_day` for that game (default 5; 0 turns games off) and returns
  `{game, name, score, goal, goal_met, gold, ledger_id, plays_left, tired, best, played_daily}`.
  Over the cap, the error is the same `tired` line.
- Reaching the goal score pays +2 gold once a day across all games when `game_gold` is on
  (default `1`). Every round adds a ledger row of kind `game` with a note such as
  "Snack trail: 12 treats" (gold on it only when paid); game masters can undo it.
  A round also counts as the pet's daily play once per day (Happy and Bond from
  `pets.play_pet`), the same as `POST /api/pet/play`.
- Settings: `game_plays_per_day` (0–50, default 5) and `game_gold` (default on).

## Game master tools

- `POST /api/approve` and `POST /api/reject` `{ledger_id}`: resolve a pending entry
- `POST /api/bonus` `{player_id, xp?, gold?, stat_point?, reason}`: `stat_point` is a stat such as `"STR"` and raises that score by 1. Refused at 30. Undoing the bonus takes the point back
- `POST /api/undo` `{done_id}`: game masters can undo anything in their parties; players can undo their own entries from today
- `POST /api/settings` `{backlog_days?, kid_approval?, habit_wait_easy?, habit_wait_medium?, habit_wait_hard?, pet_drawings?, campaign_on?, boss_on?, boss_hp_per_hero?, game_gold?, game_plays_per_day?}`
- `POST /api/boss/skip` `{party_id?}` (game master): skip this week's party boss for the party (defaults to the game master's party). Refused once the boss was defeated. Returns `{skipped, week_start}`.
- `POST /api/starter-pack` `{}` (game master): add the starter pack to an existing game. Anything with the same name as something already there is skipped. Returns `{added, skipped, added_total, skipped_total}` with counts by category.

## Party messages

`GET /api/payload` includes `messages` (the newest 100 the viewer may see, oldest first and newest last) and `messages_unread` (a count for the viewer). Each message is `{id, party_id, from_player, from_name, to_player, to_name, body, created, mine, can_delete}`. `to_player` and `to_name` are null for a message to the whole party.

- **Privacy:** a party message (`to_player` null) is visible to everyone in its party. A private message is visible only to its sender and recipient — never to a game master who is neither, never to a third party member. The wall-screen payload (`GET /api/payload` with `X-Screen-Key` and no login) returns only party messages from the last 3 days, `messages_unread: 0`, and never any private message.
- `POST /api/message` `{to_player, body}`: `to_player` is `"party"` (or null/omitted) or another member of the sender's party. `body` is plain text, trimmed, runs of blank lines collapsed to one, 200 characters max; empty is refused. At most 20 messages per player per hour (deleted messages count); a refused send writes nothing and returns a friendly error. Returns the saved message.
- `POST /api/message/delete` `{id}`: soft delete (`deleted=1`), so it disappears everywhere. Senders can delete their own messages; a game master can delete any **party** message in their party, but never a private message between others. Refused deletes are 403.
- `POST /api/messages/read` `{}`: marks every message the player can see as read (per-player rows in `message_reads`) and returns `{read: true, messages_unread: 0}`.
- Messages older than 30 days are removed when the server starts and once a day (the first payload of the UTC day). No sounds. The app escapes message text with `HH.esc` (no links or images).
- Tables: `messages (id, party_id, from_player, to_player, body, created, deleted)` and `message_reads (player_id, message_id, read_at)`.

## Phone alerts (Web Push)

`GET /api/payload` includes `push`: `{available, public_key, messages, approvals}` for the viewer (`null` for a wall screen). `available` is false when `pywebpush` isn't installed.

- `POST /api/push/subscribe` `{endpoint, keys: {p256dh, auth}}`: send this login's alerts to this device. Only Apple, Google (FCM), Mozilla and Microsoft push addresses are accepted. An address belongs to the latest login that sent it, and is removed when that login ends.
- `POST /api/push/unsubscribe` `{endpoint}`: your own devices only.
- `POST /api/push/prefs` `{messages?, approvals?}`: true or false, per player, for all their devices. Both start on.
- `POST /api/push/test` `{}`: a test alert to the player's own devices; ignores quiet hours.
- **Messages:** everyone who can see a new message, except its sender, is told who it is from, never what it says. Messages read or deleted before sending are skipped.
- **Approvals:** the game masters whose queue an entry lands in. The first alert goes right away; later ones are combined and sent at most once an hour. Entries already handled are skipped. The alert names the player, not the entry.
- **Quiet hours:** settings `quiet_start` and `quiet_end` (`HH:MM`, default 21:00 to 07:00, equal means none) in `HABIT_HERO_TZ`. Alerts wait and go out combined afterwards.
- A push service's 404 or 410 removes the device. Trouble reaching the service is retried up to 5 times.
- Tables: `push_keys` (the signing key; never returned by the API), `push_subscriptions`, `push_prefs`, `push_queue`.
- `static/sw.js` only shows alerts and opens the app. It has no `fetch` handler and caches nothing.

## Weekly party boss

`GET /api/payload` includes `boss`: `{id, name, sprite, color, hp, damage, left,
by_player, defeated_on, days_left, last_hits, line, rage, intro, defeat_line,
week_start}`, or `null` when bosses are off (`boss_on = 0`) or this week is skipped.

- One boss per party per week, Monday to Sunday, created lazily the first time a
  party member's payload is read. Rotation never repeats last week's boss.
- `damage` = sum of `floor(xp / 5)` over the week's non-undone, non-pending ledger
  rows for players in the party (computed every time; an undo takes it back).
- `hp` = `boss_hp_per_hero` (default 40) × heroes in the party, stored when the boss
  appears. `by_player` maps `player_id` to damage (0 for heroes who have not hit yet).
- First time `damage >= hp`, `defeated_on` is set and each hero with 1+ damage gets
  +10 gold, +1 treat and a `bonus` ledger row "Defeated &lt;name&gt;" (never paid twice,
  never undone). Undoing an entry later never removes the win or the rewards.
- `line` is the boss's current quote (`intro`, a rage line at 50% or 20% HP left, or
  `defeat_line`); `last_hits` lists the five newest damage-dealing rows
  `{player, player_id, damage, note, when}`.
- If the week ends with the boss standing it slips away; nothing is taken away.

## Campaign

Off by default (`campaign_on`). While off, `campaign` in the payload is `null` and every
route below is a 400; nothing is deleted. The rules are in `campaign.py`.

`GET /api/payload` includes `campaign`: `{party_id, finished, chapter}`. `finished` counts the
chapters in the storybook. `chapter` is the open one or `null`: `{id, party_id, title, scene,
next_scene, goal, deeds, filled, ending, started_on, ended_on, links: [{kind, id, title, line, deeds}],
actions: [{id, player_id, name, body, reply_to, created, can_delete}]}`.

- A deed is one finished quest, or one habit on one day by one hero, dated on or after
  `started_on`. Pending and undone entries don't count.
- `next_scene` is `""` until the bar has filled once; it then stays shown. Game masters also get
  `next_scene_draft`. The wall screen never does.
- `POST /api/chapter` (game master) `{id?, party_id?, title, scene, next_scene?, goal?, links: [{kind: "quest" | "habit", id, line?}]}`:
  opens a chapter or changes one. One open chapter per party. `goal` is 1 to 500 (default 10) and is
  fixed once the bar has filled. For a finished chapter only `title`, `scene`, `next_scene` and `ending` change.
- `POST /api/chapter/end` (game master) `{chapter_id, ending}`: closes it, at any time.
- `POST /api/chapter/delete` (game master) `{chapter_id}`: also deletes its actions.
- `POST /api/chapter/act` `{chapter_id, body, reply_to?}`: up to 200 characters, 20 per hero per chapter.
  `reply_to` is an action to add to; additions stay one level deep.
- `POST /api/chapter/unact` `{action_id}`: your own, or any for a game master, while the chapter is open.
- `GET /api/storybook` returns `{chapters}`, the finished ones, newest first.
- Tables: `chapters`, `chapter_links`, `chapter_actions`.

## Hero rooms

`GET /api/payload` also includes `furniture` (catalog), `player_furniture`
(owned rows with `x`/`y` grid coordinates, or null when in storage) and `rooms`
(`player_id, wallpaper, floor`). Furniture rows carry `fw`, `fh`, `overhang`,
`canvas_w` and `canvas_h` (1 tile = 16×16 art pixels; canvas height is footprint
rows × 16 plus overhang).

- `POST /api/furniture` `{id?, name, slot, rarity?, price?, color, accent, pixels}` (game master). `slot` sets the footprint and canvas:

  | `slot` | Footprint | Canvas | Overhang |
  |---|---|---|---|
  | `bed` | 3×3 | 48×64 | 16 |
  | `desk` | 3×1 | 48×40 | 24 |
  | `bookshelf` | 2×1 | 32×48 | 32 |
  | `plant` | 1×1 | 16×32 | 16 |
  | `tree` | 1×1 | 16×48 | 32 |
  | `rug` | 4×2 | 64×32 | 0 |
  | `rug_small` | 2×1 | 32×16 | 0 |
  | `window` | 2×2 | 32×32 | 0 |
  | `picture` | 1×1 | 16×16 | 0 |
  | `banner` | 2×1 | 32×16 | 0 |

  `pixels` are `[x, y, paint]` cells inside that piece's canvas (paint `m`, `l`, `d`, `a`, `k` or `w`; furniture outlines use the dark shade, not ink). Official designs can't be edited.
- `POST /api/furniture/delete` `{id}` (game master). Refused for official designs or furniture heroes own.
- `POST /api/furniture/buy` `{furniture_id, player_id?}`: buys a piece with gold and puts it in storage.
- `POST /api/room/place` `{owned_id, x, y}`: free placement on a 13-column, 10-row room (4 wall rows + 6 floor rows). `x` is the left column (0–12). For wall pieces (`window`, `picture`, `banner`), `y` is the top wall row (0–3 for 1-high pieces, 0–2 for a 2-high window). For floor pieces (`bed`, `desk`, `bookshelf`, `plant`, `tree`, `rug`, `rug_small`), `y` is the top floor row (0–5). Rugs (`rug`, `rug_small`) may overlap anything (they are drawn under); other pieces can't overlap another solid piece in the same zone. Floor pieces are anchored by the bottom of their canvas, so a tall piece on the back floor row overlaps the bottom of the wall naturally.
- `POST /api/room/remove` `{owned_id}`: puts a piece back in storage.
- Old fixed `spot` placements and old 24×24 designs are migrated on boot; saved placements that no longer fit the new grid are moved to the nearest free tile (or returned to storage if there is no room). `x`/`y` are null while a piece is in storage.
- `POST /api/room/colors` `{wallpaper?, floor?, player_id?}`: free room color presets (hex colors).

## Family dashboard bridge

`GET /api/rpg` and `POST /api/rpg` speak the older family dashboard's format so
the dashboard can proxy to Habit Hero. They accept a player token or the shared
key (`HABIT_HERO_SHARED_KEY`) with `X-Dashboard-Parent` and
`X-Dashboard-Actor` headers. See `docs/dashboard-proxy.md`.

## Gear forge (pixel gear drawn by a game master)

- `POST /api/items` `{id?, name, slot, rarity, color, accent, pixels, party_id?}` (game master). `slot` is head, body, weapon, offhand, back, feet or gloves. `pixels` is a list of `[x, y, paint]` cells on the 34x42 avatar grid, drawn on a human hero (head top at row 7). Paint is `m` main, `l` light, `d` dark, `a` accent, `k` ink or `w` white. The avatar shifts the drawing to fit other races. Returns the item with `key` (`custom:<id>`).
- `POST /api/items/delete` `{id}` (game master). Refused while a hero owns the item or a habit uses it as a trophy.
- `POST /api/items/give` `{item_key, player_id}` (game master). Gives a catalog or forged item.
- `POST /api/items/add` `{item_key}`. Puts one free copy of your own design (`custom:<id>`) in your inventory. Game masters can add any design they manage. Official designs are refused.
- `POST /api/items/break` `{inventory_id}`. Removes drawn gear that was added or given from your own inventory. The design stays. Loot, trophies and bought gear are refused.
- `POST /api/items/swap` `{inventory_id, item_key}`. Breaks the item and adds another of your designs for the same slot. If the old one was worn, the new one is worn.
- Habits take `trophy_item`: empty for the stat's default, a built-in shape (`gloves`, `boots`, `broom`, `tome`, `circlet`, `cape`) or `custom:<id>`. A forged trophy keeps its drawing and takes its main color from the material (leather, iron, gold, crystal, flame).
- The armory accepts `custom:<id>` keys. Inventory rows for forged items carry `pixels`, `color` and `accent`. The payload carries `custom_items` and `trophy_choices`.

## Character modeler (hair styles, beards and races drawn by a game master)

- `POST /api/looks` `{id?, kind, name, data}` (game master). `kind` is `hair`, `beard` or `race` and can't change on edit. `data` has `front` and `back` lists of `[x, y, paint]` cells on the 34x42 grid, drawn on a bald human (head top at row 7); `back` is painted behind the body and is dropped for beards. Hair and beards paint with `h` (the hero's hair or beard color), `l`, `d`, `k`, `w`. Races paint with `s` (the hero's skin), `l`, `d`, `a` (the race's accent), `k`, `w`, and add `skins` (1 to 8 colors), `accent`, `short` (halfling height) and `noEars`. Returns the look with `key` (`custom:<id>`).
- `POST /api/looks/delete` `{id}` (game master). Refused while a hero uses it.
- `POST /api/character` accepts `custom:<id>` for `race`, `hairStyle` and `beardStyle`, and `bald` for `hairStyle`. The payload carries `custom_looks`.
- Quests with no one assigned are bounties: one-off, on the bounty board, claimed by the first to finish. Assigned quests show on those heroes' character sheets.
