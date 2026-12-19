# Habit Hero API spec (Phase 1)

All JSON bodies and responses. Errors are `{error: "..."}` with appropriate HTTP status.

## Auth

`POST /api/login`
- body: `{name, pin? password?, device?}`
- response: `{token, player_id, is_gm, parties}`
- rate limited: 5 failures lock the name for 10 minutes.

`POST /api/logout` — session cookie/token cleared.

`GET /api/me` — current session player: `{id, name, party_id, is_gm, color}`.

## Game state

`GET /api/payload` — everything the front-end needs:
- `players` (GM sees all in assigned parties; kid sees only self/party)
- `parties`
- `quests`, `habits`, `goals`, `rewards`, `armory`
- `ledger` (recent done entries, pending approvals for GM)
- `inventory`, `pets`, `trophies` (empty in Phase 1)

## Players & parties

`GET /api/players`
`POST /api/players` — GM only. Body: `{name, party_id, is_kid, pin?, password?, color?}`.

`GET /api/parties`
`POST /api/parties` — GM only. Body: `{name}`.

## Quests

`POST /api/quest` — save/create. Body: `{id?, title, diff, xp?, gold?, stats?, repeats?, party_id?, assigned_to:[ids], due?}`.
`POST /api/quest/done` — body: `{quest_id, player_id, date?}` (`date` enables backlog).
`POST /api/quest/undo` — body: `{done_id}`.
`POST /api/quest/delete` — body: `{quest_id}`.

## Habits

`POST /api/habit` — save/create. Body: `{id?, title, stat, week_aim, party_id?, assigned_to:[ids]}`.
`POST /api/habit/tick` — body: `{habit_id, player_id, date?}`.
`POST /api/habit/delete` — body: `{habit_id}`.

## Goals

`POST /api/goal` — save/create. Body: `{id?, title, size, stat, player_id}`.
`POST /api/goal/progress` — body: `{goal_id, amount}`.
`POST /api/goal/ok` / `/api/goal/notyet` — GM resolves proposed goal.
`POST /api/goal/delete` — body: `{goal_id}`.

## Fitness

`POST /api/fit/log` — body: `{player_id, minutes, date?}`.
`POST /api/fit/undo` — body: `{done_id}`.
`POST /api/fit/target` — body: `{player_id, target}`.

## Rewards / armory

`POST /api/reward` — save/create shop item. Body: `{id?, title, price, party_id?}`.
`POST /api/reward/redeem` — body: `{reward_id, player_id}`.
`POST /api/reward/approve` / `/api/reward/deny` — GM resolves redeem request.

## GM actions

`POST /api/approve` — approve a pending kid backlog entry.
`POST /api/reject` — reject and remove.
`POST /api/bonus` — body: `{player_id, xp?, gold?, reason}`.
`POST /api/undo` — body: `{done_id}` (GM can undo any ledger row).

## Dashboard compatibility

`GET /api/rpg` — returns the same payload shape the dashboard expects (see HANDOFF).
`POST /api/rpg` — accepts `op` values from the dashboard and proxies to the internal handlers.
