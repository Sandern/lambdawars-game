# Frontline — Game Mode Design
## DISCLAIMER: PLEASE DO NOT SHARE WITH THE PUBLIC UNTIL THE PROJECT ENTERS A PLAYABLE PHASE

**Mode name:** Frontline  
**Internal id (proposed):** `frontline` / `fl`  
**Status:** Design draft (not implemented)  
**Playlist family:** Annihilation-style hybrid (maps `hlw_*` only)  
**Win model:** Competitive / Destroy HQ  
**Related WIP:** Squad Wars (`squadwars`) — kits inform `unit_cpt_*`, not the role model  

**Date:** 2026-11-02  
**Revised:** 2026-11-10 — HQ seats, captain-built HQs, RTS building lock, shared milestone payout  

---

## 1. Pitch

Classic Lambda Wars fight for the HQ, with a fixed role split:

| Role | Perspective | Job |
|------|-------------|-----|
| **Commander** | Starts the match operating the owner's first HQ | A captain who already has the RTS seat. Same body rules, same FP, same way of leaving the building |
| **Captain** | FPS on a `unit_cpt_*` body, or RTS while operating an HQ | Micro on foot. An RTS seat only comes from an HQ, and only one captain operates a given HQ |

Captains grow by completing **milestones**, which award personal **faction points** (Rebel: **Lambda Points**, Combine: **Overwatch Points**). Requisition, power, and scrap stay **team-shared**.

**Faction points are the spend currency for both roles:**

- **Commanders** spend FP to unlock **faction abilities** (v1: Dog teleport, dropships — **10 FP** each for testing, plus existing tech/building prereqs).
- **Captains** spend FP in two ways (**10 FP** each for testing; scale later):
  - **Regular army units** (`unit_rebel`, rebel scout, `unit_rebel_flamer`, and the rest of the normal roster): one unlock, **permanent for the match**. Re-equipping that unit does not cost FP again.
  - **`unit_cpt_*` bodies:** pay FP **every time** they switch into that body. There is no permanent unlock.
- Captain kits use **normal Annihilation/DestroyHQ abilities** with their usual `techrequirements` (e.g. `grenade`, not unlocked-free `grenade_soldier`). Dedicated defs like `unit_cpt_soldier` exist so the body is captain-only; ability gating reuses stock ability data.

Commander and captains share one **`ownernumber`**. The commander is a captain who spawns already operating that owner's first HQ. Shared-owner milestone FP is paid to **every player of that owner who is in RTS mode** when the milestone is awarded. A captain on foot still receives personal FP for milestones they perform themselves.

**End goal:** destroy every enemy **HQ** (§8).

---

## 2. Design goals

1. Preserve the feel of LW RTS for whoever is operating an HQ; do not invent a second economy.
2. Make FPS captains feel like real units (same HP, speed, FoW, cover, abilities) with FPS-appropriate targeting rules.
3. Shared `ownernumber`: buildings, the army, and captain bodies belong to that owner. Owner-level milestone FP goes to everyone on that owner who is in RTS mode at payout. Each player still has a personal FP balance for unlocks.
4. Keep death meaningful: dead captains wait on an **HQ respawn production queue**, then re-enter on a free starter body (regular-unit unlocks remain; `unit_cpt_*` still costs FP on every later switch).
5. Reuse existing systems (`SetControlledUnit`, Destroy HQ economy, stock abilities + `techrequirements`, the bunker ability, salvage).

---

## 3. Existing foundation (what we build on)

| System | Where | Notes for this mode |
|--------|-------|---------------------|
| FPS possession | `wars_game/abilities/powers/controlunit.py`, `core/units/base.py`, `basecombat.py` | `SetControlledUnit` / `UserCmd`. Sandbox `controlunit` already possesses a unit. Operate is added here, not in Frontline |
| RTS vs FPS binds | `cfg/config_rts_default.cfg`, `cfg/config_fps_default.cfg` | FPS cfg has movement/jump/duck; **no** ability hotkeys yet |
| Annihilation | `wars_game/gamerules/annihilation.py` | Production-critical building wipe |
| Competitive | `wars_game/gamerules/destroyhq.py` | HQ-only win; unit limits; scrapyards → engineers |
| Resources | `core/resources.py`, `wars_game/resources.py` | Per-`ownernumber`; ally split flags exist; **no** faction-point type yet |
| Engineer / Stalker | `wars_game/units/rebel.py`, `stalker.py` | Build + salvage scrap |
| Bunker ability | `wars_game/abilities/garrison.py` | RTS units still load into bunkers. A captain **operates** the bunker instead — see §7 |
| Squad Wars chars | `char_*` in rebel/combine/metropolice; `SquadWars` in annihilation.py | Templates for dedicated **`unit_cpt_*`** captain defs; mode itself unfinished |
| Ability grid | `hotkeymgr.py` — QWER / ASDF / ZXCV → slots 0–11 | Remap to number row for captains |

**Not present today (must be designed/built):**

- Commander vs captain lobby roles
- Per-commander economy: one owner per commander, captains on that commander share it  
- Faction points (`lambda` / `overwatch`)  
- Milestone tracking  
- FPS ability activation + range-clamped targeting  
- Duck → cover spot  
- Operate is a **shared possession action**, not a Frontline rule. Any controlled unit (sandbox `controlunit` or a captain) that uses a production building gets the same RTS view, HUD, selection, and Space exit (§7.3)  
- Frontline HQ: one captain operates it and gets the RTS seat (§7.2). The role / unit switch stays on that HQ. Leaving the HQ is an ability on its menu. Regular engineers cannot build an HQ in this mode; a player-controlled `unit_cpt_engineer` can  

---

## 4. Lobby & roles

### 4.1 Slots

A match is not locked to 1v1. It can be a team game or free-for-all (`1v1`, `2v2`, `1v1v1v1`, and so on). Every commander seat is its own side.

- Any number of **commander slots** the lobby allows (1v1, teams, or FFA).
- Each slot is **1 commander + at most 3 captains**. A fourth captain cannot join that commander.
- **JOIN AS CAPTAIN** attaches a player to that commander only, and only while that slot has fewer than 3 captains.
- Empty **TAKE SLOT** rows are more commander seats. Filling one spawns another HQ with its own captain list. On the same team those commanders are allies; in FFA each is an enemy.
- **Multiple captains may use the same class**.
- Spectators unchanged.
- Maps: **`hlw_*` only** (no `sw_*`).
- CPU: optional later; a CPU seat is a CPU commander, not a captain. Exclude CPU from captain roles for now.

**Lobby data (no engine change):**

Steam lobby data is already arbitrary strings (`slot_N_*`, `player_<steamid>_*`). A captain list is one more string on the commander slot, for example `slot_0_captains` = comma-separated SteamIDs, at most three. `BuildGameData` copies that into the KeyValues blob the server already receives. C++ matchmaking does not inspect those fields.

The server still needs one `player` record per connecting SteamID, because `ApplyDataToPlayer` matches the client to `gameplayers` by SteamID and then sets `ownernumber`. Captains are their own records. They do **not** get `availablepositions`. Only the commander record has those, and only that record runs `PopulateStartSpot` (one starting HQ, one starter builder). Frontline then copies the commander's `ownernumber` onto each captain record, puts the commander into that HQ, and possesses every captain — including the commander — on a starter body.

Spawning the captain body stores that SteamID on the `gameplayers` entry and on the unit. On connect or reconnect, the same SteamID lookup calls `SetControlledUnit` on that unit. No new C++ field is required.

### 4.2 Ownership model

Each commander has their own `ownernumber`. Captains of that commander share it. Buildings, the army, and those captain bodies are that owner’s entities.

A second commander does not merge into the first base. They get their own owner, HQ, and captain roster. Same team only sets the existing ally relationship between those owners.

Captains:

- Do **not** get a personal requisition / scrap / power pool — they spend the shared owner pool.
- Hold a **personal faction-points balance** (Lambda / Overwatch) for regular-unit unlocks and per-switch `unit_cpt_*` fees.
- Are **not controllable** by another player in RTS mode (no repossess, no move/attack orders) even though ownership matches. The commander is one of these captains.

`unit_cpt_*` bodies **do not count toward population** (§7.8). A regular army unit still does, including when a captain is possessing it.

### 4.3 Spawn

- Match starts like Competitive, once per commander: that owner’s first HQ + starter builder.
- The commander is a captain. They spawn already **operating that HQ**: RTS camera, RTS HUD, the HQ selected. Their body is the same starter as the other captains, and leaving the HQ returns them to FPS on it.
- They leave the HQ with an **ability on the HQ menu**. That ability drops them to FPS on their starter body. Another captain can then operate that HQ, if nobody else is in it.
- Other captains spawn on foot, possessing a starter:
  - Rebels → `unit_cpt_engineer`
  - Combine → `unit_cpt_stalker`
- Captain bodies spawn for the commander and for each captain joined to that slot. The join cap stays **3 captains besides the commander**.
- A captain other than the one who started in the first HQ gets an RTS seat by **building their own HQ** and operating it. Only a player-controlled `unit_cpt_engineer` can construct that HQ (§7.7). Only **one** captain operates a given HQ.
- On foot, a captain has no free strategic camera (§7.9). The strategic camera is the HQ seat. While dead / waiting on the respawn queue they stay in locked RTS view until the replacement unit finishes, then auto-possess. They do not keep an HQ seat through death.

---

## 5. Economy

### 5.1 Shared (team)

| Resource | Who sees/spends | Notes |
|----------|-----------------|-------|
| Requisition | Commander + captains (when producing / tech) | Same income rules as base mode (HQ ticks, CPs, etc.) |
| Power | Same | Combine primary secondary; rebel power as today |
| Scrap | Same | Rebel salvage / junkyards |

Producing units or unlocking upgrades while a captain is **operating** a building **deducts shared requisition/power/scrap**, same costs as RTS menus.

### 5.2 Personal — Faction Points

New resource types (names in UI; ids proposed):

| Faction | UI name | Internal id (proposed) |
|---------|---------|------------------------|
| Rebels | Lambda Points | `lambda` |
| Combine | Overwatch Points | `overwatch` |

Rules:

- **Not** interchangeable with requisition / power / scrap.
- **Shared owner FP:** milestones achieved by **any** unit of that `ownernumber` — including captain bodies — pay **every player of that owner who is in RTS mode** at that moment. Each of them receives the full award into their own FP balance. A captain on foot does not receive this payout. The player who started as commander receives it only while they are still operating an HQ. There is no separate spillover percentage.
- **Personal FP:** when a captain personally completes a milestone, that captain also receives FP into their personal balance, whether they are on foot or in an HQ.
- **HQ menu spends FP on:** v1 faction abilities — **Dog teleport**, **dropships** — **10 FP** each (test values) **plus** existing tech/building prereqs. Whoever is operating that HQ can buy them, from their own FP.
- **Captain spends FP on:** regular army units and `unit_cpt_*` bodies — **10 FP** each for testing (scale by power later). A regular unit is unlocked once for the match. A `unit_cpt_*` body is paid again on every switch.

### 5.3 Who earns faction points

| Actor | Earns FP when |
|-------|----------------|
| Each player currently in RTS mode on that `ownernumber` | Any shared-owner milestone by units under that owner (RTS army **and** captains). Everyone in an HQ at payout time receives it |
| Captain (player) | Milestones they personally perform — **extra** personal FP for unlock spending, on foot or in RTS |

A player who is both the actor and in RTS mode can receive both. A captain on foot receives only the personal award. No percentage split.

---

## 6. Captains — character & progression

### 6.1 Unit parity

While possessed, the captain’s body **is** an RTS unit:

- Same max health, armor, movement speed, turn rules as that unit type  
- Same `viewdistance` / FoW contribution; **cannot see through fog**  
- Can use cover when ducking near a cover position (~**32 units** — see §9.1)  
- Can use that unit’s abilities (with FPS targeting rules — §9.4)  
- Jump: keep current possession jump behavior; refine later  

### 6.2 Starter class

| Faction | Starter unit | Role |
|---------|--------------|------|
| Rebels | `unit_cpt_engineer` | Build, repair, salvage |
| Combine | `unit_cpt_stalker` | Build, repair (Combine build tree) |

### 6.3 Upgrades & unlocks

- Role changes are done from the **operated HQ** (§7.2).
- Each purchase costs **10 FP** (test value; scale later).
- **Regular army units** are a one-time unlock. Re-selecting that unit later does not cost FP again.
- **`unit_cpt_*` bodies** cost FP on every switch, including a body the captain has used before.
- Ability / building gates come from stock abilities’ `techrequirements` (e.g. `grenade` → `build_reb_munitiondepot`). Do **not** use SW free variants like `grenade_soldier`.
- **Competitive / Destroy HQ `unit_limits` apply as-is** to captain-chosen bodies too.

**Two body families:**

| Family | Examples | Switch method |
|--------|----------|---------------|
| **Captain units (`unit_cpt_*`)** | `unit_cpt_engineer`, `unit_cpt_stalker`, other dedicated cpt defs | **Morph** — change class on the **same entity** (no destroy/recreate). Transform channel lasts that unit’s **`buildtime`**. |
| **Regular army units** | rebel scout, `unit_rebel_*`, Dog, sniper, combine elite, Strider, hunter, … | **Replace** — remove old body, produce/spawn a new one at the **normal production building** for that unit (e.g. combine elite at Special Ops), same as RTS. Wait = **`buildtime`**. |

While morphing or waiting on a replace spawn, captain uses **locked RTS view** (§7.9).

**Commander faction abilities (v1):** Dog teleport, dropships — **10 FP** each (test) + existing techreqs.

Illustrative purchases (~10 FP test each): regulars such as rebel scout, `unit_rebel`, `unit_rebel_flamer` (unlock once); `unit_cpt_*` bodies other than the free death starter (pay every switch). Starters `unit_cpt_engineer` / `unit_cpt_stalker` are still the free HQ respawn body.

### 6.4 Death & respawn production queue

On death of the possessed unit:

1. Captain loses the body; FP balance and **regular-unit unlocks are kept**.  
2. HQ automatically queues a replacement **`unit_cpt_engineer` or `unit_cpt_stalker`** (faction starter) — morph/replace rules above don’t apply to this forced starter respawn; it’s an HQ queue produce.  
3. **`costs = []`**. Wait = starter **`buildtime`**. This forced starter does not charge FP.  
4. **FIFO by death time**; same timestamp → **random**.  
5. Waiting = locked RTS view until body ready → auto-possess.  
6. Afterward, HQ can replace into an unlocked regular unit at no extra FP, or morph into a `unit_cpt_*` body for another **10 FP**.

**Other RTS players:** a player in RTS mode cannot repossess a captain unit and cannot order it. Captain bodies stay captain-locked even though the `ownernumber` matches.

### 6.5 Milestone catalogue (captains)

**Every milestone awards exactly 1 FP** to the captain’s personal balance when they meet the threshold below. The same event also pays 1 FP to each player of that `ownernumber` who is in RTS mode (§5.3, §6.6).

| Milestone | Rule |
|-----------|------|
| Combat | **1 FP per 5 kills** by that captain’s character |
| Production / unlocks spend | **1 FP per 100 requisition** spent by that captain (unit production, unlocks, etc.) |
| Construction spend | **1 FP per 100 requisition** worth of buildings they constructed (e.g. barracks at 50 req → **2** barracks = 1 FP) |
| Capture | **1 FP per control point** they contributed to capturing |

Track progress with counters (kills mod 5, req spent accumulators, etc.). No fractional FP — only whole points at thresholds.

### 6.6 Shared owner milestones

Owner-level milestones use the same **1 FP** size, counted across the shared `ownernumber` (army + captains): spends, kills, and captures under that owner. The award goes to **every player of that owner who is in RTS mode** when it pays, not to a single commander balance. Counters stay on the owner. Who is in an HQ is checked at payout.

---

## 7. Buildings & interaction

Operating a building is **not Frontline-exclusive**. It is part of controlling a unit. Sandbox `controlunit` and a Frontline captain use the same action: use a building you own, and you operate it.

Frontline adds the HQ rules on top of that shared action. An HQ is operable, by **one captain**. The player who took the commander seat spawns already in it. Other captains build their own HQ before they can take an RTS seat. While a player is in RTS mode, a building someone else is operating cannot be selected or ordered. The role / unit switch stays on the operated HQ.

### 7.1 Interaction key

On foot the captain uses the FPS bind set. **E** (`+use`) interacts: deliver scrap, mount a turret, or start operating a building, including an HQ that nobody else is operating.

Operating a production building switches the captain to the **RTS bind set**. **E** is then the ability grid key (slot 2), not exit. Leave that building with **Space**.

An **HQ** is the RTS seat. Its menu has an ability that leaves the building and returns the captain to FPS on their body. Space is not that exit.

**Escape** stays `cancelselect`. It cancels a pending ability target or placement and does not leave the building.

**Space** in the RTS config is `wars_jumptolastnotification` (pan to the last alert). While operating a production building other than the HQ, Space stops operating and returns the captain to FPS on their body. On foot, Space remains jump.

### 7.2 HQ

An HQ is operable by **one captain**. A second player cannot enter it, select it, or use its menu while that captain is inside.

- The commander spawns already operating the owner's first HQ.
- Any other captain operates an HQ only after they **construct one** (§7.7).
- Operating the HQ is RTS mode: strategic camera, RTS HUD, the owner's army, and buildings that nobody else is operating.
- A building another player is operating is locked. The RTS player cannot select it or give it orders. The operator keeps its menu.
- The HQ menu includes the role / unit switch, the faction abilities, and a **leave** ability. That ability is how the captain exits the HQ and returns to FPS on their body.
- Choosing a **`unit_cpt_*`** → **morph** on the current entity after **`buildtime`**.
- Choosing a **regular army unit** → **replace** body; new unit spawns from its normal production building (Special Ops for elite, etc.) after **`buildtime`**.
- During morph/replace wait: locked RTS view (§7.9). The HQ seat is not kept through that wait.

### 7.3 Production buildings (operate)

Shared by every possessed unit. Sandbox and Frontline do not get different menus or camera rules.

Eligible (can produce or host a useful menu): barracks, the Combine garrison building, armory / munition depot, special ops, factories, **scrap yards / junkyards** (they produce units), etc.

On use, while the player is controlling a unit:

1. The player **operates** the building (one operator per building).
2. They switch to **RTS view**, the **RTS HUD**, and the **RTS keybinds** (QWER / ASDF / ZXCV). The camera stays locked on that building (§7.9).
3. That building is **selected**. Its normal production menu is what they see. They are not given a separate operate panel.
4. They cannot select anything else: no other unit, no other building, no box select, no control groups. They can use the selected building’s menu, or leave.
5. They **cannot shoot** from the building while operating (except bunkers — §7.5).
6. Production spends that owner’s resources.
7. In Frontline, hitting production milestones awards FP. Sandbox has no FP.
8. **Space** → stop operating and return to FPS on the controlled unit. The FPS bind set comes back with that view.

While that session lasts, a player in RTS mode at an HQ cannot select this building or give it orders.

### 7.4 Non-operable buildings

The controlled unit can only operate buildings that have a **real production / ability menu**. Deny anything that only **passively** generates resources or stats and has **no** unit/upgrade queue:

- Power generators, energy cells, and other pure power eco  
- Shelters / billets (pop / housing only)  
- Barricades and other prop defenses with no menu  
- Any building flagged `captain_operable = False`

**Not on this list:** scrap yards / junkyards — they can produce units, so a controlled unit **may operate** them.

(Maintain an explicit data list; default deny = “passive-only / no queueable production.”)

### 7.5 Bunkers (exception)

- A controlled unit **operates** a bunker. Same switch as any other building: RTS view, RTS HUD, RTS keybinds, camera locked, and that bunker selected.
- They still cannot select other units or buildings. Leave with **Space** (§7.1).
- Unlike a production building, a bunker still uses the existing combat-garrison ability so the unit can fire from a bunker slot.
- Population follows the unit. A `unit_cpt_*` body does not consume bunker population. A regular unit does, whether a captain is possessing it or not (see §7.8).
- Several captains may be in the same bunker. Each `unit_cpt_*` takes no slot. A regular unit they are playing takes a slot like any other copy of that unit.

### 7.6 Manned turrets

- Captains may **mount** unoccupied manned turrets.  
- Dismount with E.  
- Mounted captain controls turret fire; FP for kills while mounted.

### 7.7 Engineer / Stalker build & scrap (FPS)

| Action | Input | Constraint |
|--------|-------|------------|
| Construct / repair | Look at unfinished/damaged building, **hold LMB** | Must be in engineer construct range (next to building) |
| Construct an HQ | Same construct flow, on a player-controlled `unit_cpt_engineer` | Frontline only. Regular engineers and the Combine builder lose HQ construction. An unpossessed `unit_cpt_engineer` does not have it. Combine captains build one after switching into that body |
| Collect scrap | Look at scrap marker, **hold LMB** | Channel like `salvage` |
| Deliver scrap | **E** | Deliver to nearest valid scrapyard / HQ |

Build placement for new structures: FPS targeting with **radius clamp** (§9.4), not map-wide RTS placement.

### 7.8 Captain population & commander eject

**Population**

Population is a property of the unit, not of who is controlling it.

- A **`unit_cpt_*`** body does not occupy army population, and it does not count against a bunker’s `maxpopulation`.
- A **regular army unit** keeps its normal population. A captain possessing a rebel, scout, flamer, or any other non-`unit_cpt_*` unit does not remove that cost. The same unit costs the same population in sandbox.
- RTS units ordered into a bunker still consume garrison slots as today.

**Commander eject / kick**

- A player operating an HQ may unload / eject **anyone** from a bunker (RTS units and captains), same as the existing bunker unload — no special captain immunity.
- If a captain is ejected (or leaves with Space), they return to FPS on their body outside the bunker.
- Production buildings use the same Space exit. A mounted turret stays on the FPS bind set, so the captain still dismounts that with E.

### 7.9 Camera while possessing a unit

Free strategic pan is a **player** restriction. It is not a limit on the unit, and it does not change FPS mouse look. On foot, the player still looks around normally.

**Shared possession flag.** Set it when `SetControlledUnit` gives the player a unit. Clear it when a separate release calls `SetControlledUnit(None)`, or when that unit dies. While the flag is set, that player cannot free-pan the RTS camera. Clearing the flag gives sandbox its normal RTS camera back, so the player is not stuck after they stop possessing.

**Control Unit is locked while the flag is set.** The sandbox button and `wars_abi controlunit` do nothing for the whole possession. That includes the operate HUD: the building is selected and the RTS tools are on screen, and the button would otherwise still be clickable. Today `AbilityControlUnit.StartAbility` treats “already controlling a unit” as an instant `SetControlledUnit(None)`. Running that from the building menu would drop the unit while the operate session still has the building selected.

Sandbox release is a different action, and it is only available on foot. If the player is operating a building, Space leaves the building first and returns them to FPS on the unit. The release then clears the unit and the flag. It does not run `controlunit`. Dying clears the flag the same way.

**Frontline** gives the strategic camera only while a captain is operating an HQ. On foot, and during the respawn wait, free pan stays off. Death clears the possession flag and does not leave a captain with a free camera. Captains never get `controlunit`. The player who started as commander is a captain in the first HQ, so they use that RTS seat rather than a separate always-on strategic camera.

`controlunit` does not change `ownernumber`. It only runs when the player and the unit already share one. A second, fogged ownernumber is not the camera lock. Swapping owners would split fog of war from the base and from the shared economy.

| State | View | Binds and HUD |
|-------|------|----------------|
| Alive, on foot | FPS on their body. Mouse look works | FPS config. Abilities on the number row. E is use |
| Operating an HQ | RTS mode. Strategic camera, the owner's army, and buildings with no operator. An operated building cannot be selected | RTS HUD and QWER / ASDF / ZXCV. Leave with the HQ menu ability, back to FPS on the body |
| Operating a production building or bunker | RTS view, camera locked on that building. The building is the only selection, so its menu is open | RTS HUD and QWER / ASDF / ZXCV. Cannot select anything else. Space leaves. Escape only cancels the current order |
| Dead / respawn queue waiting (Frontline captain) | RTS view, camera locked, until the body is ready | RTS HUD. Nothing to select and no building menu. The Frontline lock stays on even though the possession flag cleared |
| Sandbox, after exit or death | Normal RTS camera | Possession flag is off |
| Match end | Whatever end-screen / scoreboard uses | |

On exit from a building, eject, or respawn possess → restore FPS on that unit. The possession flag is set again when they possess the new body.

---

## 8. Win / lose

**Win condition (locked):** destroy the enemy **HQs** — same model as Competitive (`destroyhq`). The starting HQ and every HQ a captain builds count. A side is defeated when it has no HQ left.

Commander and captains share that outcome.

Maps: **`hlw_*` only**.

---

## 9. Controls & abilities

### 9.1 Movement (captain)

On foot the captain must be on the FPS config. `config_fps_default.cfg` binds WASD to `+forward`, `+moveleft`, `+back`, and `+moveright`. The live game does not do that today. `config.cfg` has `cl_active_config "config_rts"`, so W is `+hotkey_w` and only the arrow keys are `+forward`. `OnUserControl` never swaps that config, which is why WASD does nothing while controlling a unit and the arrows still move it.

Possession has to switch the client to the FPS config when the flag turns on, and back to the RTS config when the flag clears. Both WASD and the arrows can be bound to movement in the FPS config. They send the same buttons. `UserCmd` applies them to the unit. They do not pan the strategic camera, and they do not fire an ability, because the ability grid is not bound in that config.

The RTS config is the one that puts `+hotkey_*` on WASD and movement on the arrows. That config is active while operating a building. While watching a cast, the captain stays on the FPS binds and movement is ignored, so a key neither walks the body nor starts another ability. The camera is locked either way.

- WASD and the arrow keys — move on foot  
- Mouse look  
- Jump (bound; refine per unit `canjump`)  
- Duck — **must** grant cover when within ~32 units of a cover position (new wiring; today cover is AI spot-based, not duck)  
- LMB / RMB — primary / secondary fire as unit weapons  
- E — use while on foot: operate a building or an unoccupied HQ, deliver scrap, mount a turret. Not the exit key once RTS binds are active  
- Space — jump on foot. While operating a production building or bunker, leave it (replaces `wars_jumptolastnotification`, which a locked camera cannot use). The HQ is left from its menu ability, not with Space  
- Escape — `cancelselect` only. Cancels a pending ability target. Does not leave an operated building

### 9.2 Watching a cast

Some abilities are worth seeing from outside the body. Add a flag on the ability, `preview_in_rts`, default off.

- **On** for a channel or a visible animation: throwing a grenade, placing a mine, and similar.
- **Off** for anything that resolves immediately: heal, placing a building, and other instant casts.

Targeting stays in FPS (crosshair, §9.4). When the cast actually starts and `preview_in_rts` is set, the captain switches to a locked RTS camera on their own unit and watches the animation. They are still possessing that unit. The FPS binds stay in place and movement is ignored, so the body plays the animation instead of walking off. `Completed` or cancel returns them to FPS on the same unit.

### 9.3 Ability bar remapping

RTS grid slots → number row for captains:

| Number key | RTS hotkey | Grid slot |
|------------|------------|-----------|
| `1` | Q | 0 |
| `2` | W | 1 |
| `3` | E | 2 |
| `4` | R | 3 |
| `5` | A | 4 |
| `6` | S | 5 |
| `7` | D | 6 |
| `8` | F | 7 |
| `9` | Z | 8 |
| `0` | X | 9 |
| `-` | C | 10 |
| `=` (optional) | V | 11 |

Implementation note: FPS config needs `+hotkey_*` (or a dedicated captain ability path) — currently missing from `config_fps_default.cfg`.

### 9.4 Ability targeting in FPS

Point-and-click RTS abilities must be retargeted:

**Default rule (ground / building placement / grenade-like throws):**

1. Ray from eye along crosshair.  
2. Clamp impact point to a **max range** from captain origin (ability-specific; often equals RTS ability range).  
3. If the player looks at a point inside range, ability lands **exactly there**.  
4. Looking past max range → land at max range along that aim direction (including upward arcs for grenades: toss follows aim, impact still clamped).  
5. You cannot “RTS click” the enemy base from your base.

**Exceptions (no range clamp / not point-and-click):**

- Combine elite energy sphere (projectile shot)  
- Rebel explosive bolt (weapon projectile)  
- Self-buffs / toggles (invisibility, etc.)  
- Other non-target or weapon-fired abilities as listed in data (`fps_targeting = weapon | self | clamped_ground`)

Construct placement uses the same clamp: buildings only place within construct radius of the captain.

### 9.5 RTS controls from an HQ

Whoever is operating an HQ has the strategic camera, selection, and the QWERASDFZXCV grid. They command the owner's army and any building that has no operator. A building someone else is operating is refused. They leave the HQ with the ability on its menu and return to FPS on their captain body. Sandbox `controlunit` stays cheat/dev; Frontline captains do not get it.

---

## 10. UI / HUD

### Captain

- FPS crosshair + existing controlled-unit health (`cunit_display`) while on foot  
- While operating: the normal RTS HUD, with that building selected and its production menu showing  
- Faction points (personal), including shared-owner payouts received while in an HQ  
- Shared team requisition / power / scrap readout  
- On foot, ability bar on the number row. While operating, the RTS grid (QWER / ASDF / ZXCV)  
- Milestone toasts (“+N Lambda Points — Barracks completed”)  
- HQ unit switch and the leave ability live on the operated HQ menu

### Commander

The commander uses the captain HUD. At match start that is the RTS HUD, because they are already in the HQ. After they leave, it is the FPS captain HUD.

### Lobby

- Commander seats, plus **JOIN AS CAPTAIN** on a specific commander
- Match may have many commanders (including FFA). Each slot caps at **1 commander and 3 captains**

---

## 11. Balance placeholders

All numbers TBD; store in mode info / script data.

| Item | Placeholder |
|------|-------------|
| Starting shared requisition | 100 (match Annihilation/Competitive) |
| Starting captain FP | 0 |
| FP per milestone | **Exactly 1** |
| Captain kills | 1 FP / **5** kills |
| Captain req (produce/unlock) | 1 FP / **100** req spent |
| Captain construction | 1 FP / **100** req of buildings built |
| Captain capture | 1 FP / point contributed |
| Regular unit unlock FP (test) | **10** once per unit, kept for the match |
| Commander Dog teleport / dropship (test) | **10 FP** each + existing techreqs |
| `unit_cpt_*` switch | **10 FP every time** + **morph** (same entity), wait **`buildtime`** |
| Regular unit switch | **Replace** body at normal prod building, wait **`buildtime`** |
| Unit limits | Destroy HQ / Competitive limits **apply as-is** |
| Respawn body | Starter at **HQ**, cost **0**, FIFO / random tie-break |
| Match unlock persistence | **Regular units only** (no re-pay). `unit_cpt_*` is paid every switch |
| Captain camera | On foot, the player flag blocks RTS free-pan. **`controlunit` is locked while the flag is set.** The strategic camera is the HQ seat. FPS look is unchanged |
| Bunker captains | **Multiple** allowed. **`unit_cpt_*` ignores pop.** Regular units still cost pop |
| Cover engage distance | 32 units |
| Ability clamp | Per-ability `MaxRange` |

---

## 12. Implementation phases (suggested)

### Phase 0 — Design lock ✅
Resolved (see §13). No further Phase 0 work unless balance numbers change after playtest.

### Phase 1 — Mode shell
- New gamerules (`frontline`) + lobby role assignment  
- `hlw_*` maps; Destroy HQ win  
- Shared `ownernumber`; personal captain FP resource  
- Spawn the commander already operating the first HQ, and the other captains on `unit_cpt_engineer` / `unit_cpt_stalker` via `SetControlledUnit`  
- Possession flag blocks that player’s RTS free-pan on foot. Operating an HQ is the RTS seat. Frontline keeps the lock on after death

### Phase 2 — Captain FPS loop
- FPS ability hotkeys (number row)  
- Clamped ground targeting for `AbilityTarget`-style abilities  
- Duck → cover  
- Engineer/stalker construct/salvage FPS interactions  

### Phase 3 — Buildings
- HQ is an RTS seat for one captain. The commander starts in the first HQ. Others build their own with a player-controlled `unit_cpt_engineer`. Leave is an HQ-menu ability. RTS mode cannot order a building someone else is operating  
- Operate production buildings (exclusive): RTS view, RTS HUD, building selected, no other selection; Space leaves. Passive-only buildings stay denied; scrapyard is operable  
- Turret mount (stays FPS; dismount with E); bunker uses the same operate switch and can still fire  
- Captain pop ignore; commander may eject anyone from bunkers  
- Locked RTS camera while operating a building or bunker

### Phase 4 — Progression & respawn
- Milestone counters → 1 FP at thresholds (5 kills / 100 req / capture)  
- Shared-owner payout goes to every player of that owner who is in RTS mode at that moment  
- Unlocks (10 FP test); HQ-menu Dog/dropship for whoever is operating the HQ  
- Morph (`unit_cpt_*`) vs replace (regulars at prod building)  
- HQ FIFO starter respawn; captain-lock; unit_limits as-is  

### Phase 5 — Polish
- HUD, scoreboard FP, respawn queue UI  
- Playtest balance tables  

---

## 13. Decisions & naming

### Locked decisions

| Topic | Decision |
|-------|----------|
| Win | Destroy every enemy **HQ** (Competitive model). Built HQs count. A side loses when none remain |
| Maps | **`hlw_*` only** |
| Same class | Multiple captains may share one `unit_cpt_*` |
| RTS orders on captains | A player in RTS mode **cannot repossess** or order another captain’s body |
| HQ seat | **One captain per HQ.** The commander spawns in the first HQ. Other captains build their own. Leave is an **ability on the HQ menu** |
| HQ construction | Removed from regular engineers in this mode. Granted to a **player-controlled `unit_cpt_engineer`** |
| Operated buildings | A player in RTS mode **cannot command** a building someone else is operating |
| FP unlocks | **Regular units** permanent for the match. **`unit_cpt_*` paid every switch** |
| HQ abilities | FP **+** building/tech prereqs, spent by whoever is operating the HQ |
| Ownership | Commander + captains share one **`ownernumber`** |
| FP milestones | **1 FP** each; personal: 5 kills / 100 req produce / 100 req construct / 1 capture. Shared-owner awards go to **everyone currently in RTS mode** on that owner |
| Body switch | **`unit_cpt_*` = morph**; **regular units = replace** at normal prod building; both wait **`buildtime`** |
| Unit limits | Apply **as-is** |
| Kit / ability FP (test) | **10** FP per regular unlock, and **10** FP per `unit_cpt_*` switch; Dog teleport & dropships **10** FP each |
| Respawn | **HQ** starter queue; cost 0; FIFO / random tie; auto-possess |
| Non-operable | Passive-only / no-queue (power, billets, barricades, …) — **not** scrapyard |
| Operate building | **Shared** with sandbox `controlunit` for production buildings. Same RTS view, HUD, locked selection, Space exit. An HQ is the Frontline RTS seat: one captain, left by a menu ability |
| Bunker | Several captains may share one. **`unit_cpt_*` ignores pop.** A regular unit still costs pop, even when a captain is possessing it. Eject anyone |
| Captain camera | Possession flag blocks **that player’s** RTS free-pan on foot, not FPS look. **`controlunit` is locked while the flag is set.** Sandbox releases only from FPS, after Space leaves a building. Frontline strategic camera exists only while operating an HQ |
| Lobby (later) | Many commander slots (FFA included). Each slot: **1 commander, 3 captains max** |
| Mode name | **Frontline** |

### Still open / later

1. Scale the temporary **10 FP** unlock/ability costs after playtest.  
2. Full unlockable roster (which regulars + which extra `unit_cpt_*`).  
3. Exact Dog teleport / dropship ability ids on the HQ menu.  
4. Proper lobby UI (v1 can use temporary role picks).

---

## 14. Glossary

| Term | Meaning |
|------|---------|
| Commander | The captain who spawns already operating the first HQ. Same rules afterward |
| Captain | Player possessing a team unit. FPS on foot. RTS only while operating an HQ |
| Faction points | Personal Lambda / Overwatch points. Shared-owner milestones pay everyone currently in RTS mode. HQ abilities and regular-unit unlocks spend that balance; `unit_cpt_*` is paid on every switch |
| Faction ability | HQ-menu power unlocked with FP **+** tech/buildings, by whoever is operating that HQ |
| Milestone | Tracked helpful action that grants FP |
| Operate | Production buildings: RTS view, RTS HUD, that building selected, Space to leave. An HQ is the wider RTS seat, one captain only, left from a menu ability |
| Garrison | Existing bunker ability for RTS units. A possessed unit does not garrison; it **operates**, including bunkers |
| Captain pop | **`unit_cpt_*` only** ignores army pop and bunker `maxpopulation`. A regular unit keeps its population when a captain possesses it |
| Commander eject | A player operating an HQ may unload anyone from bunkers, including captains |
| Locked RTS view | On foot, the **player** cannot free-pan the RTS camera. FPS mouse look is separate. Operating an HQ is the strategic camera. Operating a production building stays on that one building, and Space leaves it. The HQ leave ability returns the captain to FPS. **`controlunit` stays locked while the possession flag is set.** |
| `unit_cpt_*` | Dedicated captain unit; **morph** switch (same entity, wait `buildtime`); **FP every switch** |
| Regular body | Army unit played as captain; **replace** at normal prod building; **FP once per match** |
| Respawn queue | FIFO HQ production of free starter captain bodies |
| Starter | `unit_cpt_engineer` / `unit_cpt_stalker` |

---

## 15. File touch list (when implementing)

Expected new / touched areas (not exhaustive):

- `wars_game/gamerules/` — new mode (+ info, `hlw_*` filter, Destroy HQ win)  
- `wars_game/resources.py` — `lambda` / `overwatch`  
- `wars_game/units/` — `unit_cpt_*` roster  
- `core` possession (`SetControlledUnit` / `UserCmd`) — operate building, shared with sandbox `controlunit`  
- `wars_game/abilities/` — FPS targeting; commander FP abilities  
- Frontline HQ: one operator, the commander starts inside the first one, other captains build their own, leave is a menu ability. Shared-owner milestone FP pays every player of that owner who is in RTS mode  
- Respawn production queue (HQ-hosted unless decided otherwise)  
- `core/units/basecombat.py` / cover — duck near cover spot  
- `cfg/config_fps_default.cfg` — number-row ability binds  
- Lobby / team UI — role selection  
- HUD CEF/VGUI — FP, respawn queue, and the HQ menu (unit switch, leave ability)  
- Reuse: `controlunit` possession path, Destroy HQ / Annihilation economy kits, SW kits as templates  

---

*End of design draft. Mode name locked: **Frontline**. Next step: Phase 1 shell.*
