# Frontline — Code Feasibility Research

**Date:** 2026-11-03  
**Scope:** Python game content (`lambdawars-game`) vs needs from `commander_captains_mode.md`  
**Runtime check:** `lambdawars.exe` launched (pid observed); window was on a **secondary monitor**, so automated UI monitoring on the primary display could not drive menus. Process start succeeded.

---

## Summary

| Area | Verdict | Notes |
|------|---------|--------|
| New gamerules `frontline` | **Feasible** | Clone `DestroyHQ` / `DestroyHQInfo` pattern |
| Shared `ownernumber` (cmd + captains) | **Feasible** | Engine already has `UTIL_ListPlayersForOwnerNumber` |
| FPS possess (`SetControlledUnit`) | **Feasible** | Exists; same-owner gate already outside sandbox |
| Captain never free-cams / locked RTS | **Hard** | Need input/camera policy layer; no ready “locked strategic cam” API found in Python |
| Personal captain FP + shared owner pool | **Feasible with new storage** | `resources[ownernumber]` is shared — **cannot** store personal FP there alone |
| Morph `unit_cpt_*` via `SetUnitType` | **Feasible (limited)** | Works for same entity class; not a true C++ class swap |
| Replace body at prod building | **Feasible** | `CreateUnit` / factory queue patterns exist |
| HQ free respawn queue | **Feasible** | Factory `buildtime` + zero `costs` |
| Operate buildings + menus | **Hard** | No “player operates building” mode today; must invent |
| Bunker multi-captain, ignore pop, eject all | **Feasible** | Garrison exists; pop/eject are code tweaks |
| Stock `techrequirements` / `unit_limits` | **Feasible** | Reuse Destroy HQ |
| FPS ability hotkeys + range clamp | **Feasible** | Config + `AbilityTarget` overrides |
| Cover-on-duck | **Hard** | Cover is AI spot-based; duck not wired to cover |
| Dog teleport / dropships as FP powers | **Feasible (wire-up)** | `dropsoldiers`; Dog via teleporter / `unit_dog` — need exact commander menu ability |
| Lobby Commander/Captain roles | **Later / temp hooks** | No role field today; first-pick logic is lobby UI work |

**Nothing looks fundamentally impossible in Python**, but three items are the real risk: **locked camera**, **operate-building mode**, and **personal FP storage** (because ownership is shared). Morph across wildly different unit classes (infantry → Strider) must stay on the **replace** path — `SetUnitType` does not change the entity instance/class.

---

## 1. Gamerules registration — Feasible

- Pattern: `wars_game/gamerules/destroyhq.py` → `DestroyHQ` + `DestroyHQInfo` (`name='destroyhq'`, `mappattern='^hlw_.*$'`, `unit_limits`, HQ wipe win).
- Frontline: new module + `GamerulesInfo` subclass (`name='frontline'`), same maps, Destroy-HQ win, inherit/copy `unit_limits`.

---

## 2. Shared ownernumber — Feasible

- Players already carry `ownernumber`; resources/units key off it.
- `UTIL_ListPlayersForOwnerNumber(ownernumber)` used in gamerules/abilities/units — **multiple players per owner is anticipated**.
- `PlayerDefeated` clears all players with that owner.
- Frontline needs lobby/start code to assign **one owner per team** to commander + all captains (today each lobby player usually gets their own owner).

**Risk:** Selection, FOW UI, resource HUD, and “your units” assume one human per owner in places. Must audit ally/same-owner edge cases (captain selecting commander army, commander selecting captain body).

---

## 3. Possession / FPS — Feasible

| Piece | Location |
|-------|----------|
| Ability | `wars_game/abilities/powers/controlunit.py` |
| API | `player.SetControlledUnit` / `GetControlledUnit` |
| Hooks | `OnUserControl` / `OnUserLeftControl` in `core/units/base.py` |
| Move | `MOVETYPE_WALK` while controlled (`basecombat.py`) |
| Gate | `CanPlayerControlUnit` — outside sandbox, **same owner** required |

Frontline can auto-`SetControlledUnit` on spawn without exposing sandbox cheat button. Mark captain bodies so commander selection/orders skip them (`uncontrollable` is close but also blocks selection mixing — may want a dedicated `captain_locked` flag).

**Configs:** `cfg/config_fps_default.cfg` vs `config_rts_default.cfg` — FPS lacks ability hotkeys today.

---

## 4. Camera lock — Hard

- Commander: `MOVETYPE_STRATEGIC` (see `core/gamerules/base.py`).
- Captain on foot: possession camera.
- Design needs: **never** free strategic pan for captains; locked RTS view while operate / bunker / respawn wait.

No clean Python helper found for “strategic view but camera frozen on building.” Likely need:

- Force move type / observer-like state, **and**
- Block mouse pan / edge scroll / strategic zoom inputs while locked, **or**
- CEF/VGUI overlay that isn’t true free RTS cam.

**Risk:** highest UX/engine uncertainty. Prototype early in Phase 1–3.

---

## 5. Resources / FP — Feasible with new personal store

- Team req/power/scrap: existing `resources[ownernumber]` — fine with shared owner.
- Personal Lambda/Overwatch: **must not** live only in `resources[ownernumber]` or captains would share one FP pool with the commander and each other.
- Add e.g. per-player dict / player fields + HUD, while commander spend can use commander player’s personal FP **or** an owner-level FP pool (design currently: commander credited via owner milestones; captains get personal awards).

Milestone counters (5 kills, 100 req, etc.): Python listeners on spend/kill/capture — feasible; req attribution “spent by that captain” needs tagging who initiated the spend when operating a building.

---

## 6. Morph vs replace — Feasible (with class limit)

**Morph (cpt):**

- `AbilityTransformUnit` (`core/units/abilities/unittransform.py`): channel `transform_time`, then `unit.SetUnitType(transform_type)`, optional weapon swap, `UpdateMaxHealth`.
- Medic SMG upgrade already mass-`SetUnitType`s living units (`wars_game/units/rebel.py`).
- Doc note in transform ability: *does not change instance data* — still same entity class.

→ Morph **infantry↔infantry** `unit_cpt_*` sharing compatible `cls_name`/hull: OK.  
→ Morph to Strider/Dog/Hunter: **do not** — use replace (matches design).

**Replace (regulars):**

- `CreateUnit` / `CreateUnitFancy` (`core/units/info.py`).
- Spawn at normal factory (Special Ops for elite, etc.) — reuse building production entry points.
- Wait = `buildtime`; then `SetControlledUnit`.

**Respawn starter:**

- HQ factory queue, `costs=[]`, FIFO + `random` on ties — feasible on top of `core/buildings/basefactory.py` patterns (may be a custom queue on Frontline gamerules if HQ factory API is awkward).

---

## 7. Buildings — Feasible / Hard

| Feature | Verdict |
|---------|---------|
| Garrison / bunker fire | Feasible — `wars_game/abilities/garrison.py` |
| Multi-captain in bunker | Feasible — ignore captain pop toward `maxpopulation` |
| Eject anyone | Feasible — keep stock unload; no captain immunity |
| Operate prod building (scrapyard OK) | **Hard** — need exclusive operator, locked cam, show building abilities, block shooting |
| Passive deny-list | Feasible — data flag |

---

## 8. Abilities / hotkeys / clamp — Feasible

- Grid hotkeys: `hotkeymgr.py`; RTS cfg binds `+hotkey_q`…  
- FPS: extend `config_fps_default.cfg` with number-row → same hotkey commands, or captain-specific binder while `GetControlledUnit()`.
- Range clamp: specialize `AbilityTarget.GetTargetPos` / validation when caster is player-controlled — clamp to ability range from unit origin along aim. Exceptions (energy ball, explosive bolt, self buffs) via ability flags.

---

## 9. Commander FP powers — Feasible (identify exact names)

- Dropships: `dropsoldiers` / `dropsoldiers_destroyhq` in `wars_game/abilities/powers/dropsoldiers.py`.
- Dog: produced via rebel teleporter / junkyard (`unit_dog`, `dog_unlock`, teleporter rift spawn). “Dog teleport” as a **commander FP ability** may be a thin wrapper around existing teleporter/Dog summon behavior — confirm exact UX in implementation.

Gate with FP cost **10** (test) + existing `techrequirements`.

---

## 10. Cover on duck — Hard

- Cover today: AI `TakeCoverSpot` / nav cover, not `+duck`.
- FPS cfg already binds duck; need new logic: if ducking and within ~32u of cover spot → apply in-cover bonuses.

Not blocked forever; not free either.

---

## 11. Lobby roles — Later

- No Commander/Captain role in current lobby player dict beyond faction/team/owner.
- Design: first Commander pick wins; captains anytime; no full UI rework for v1.
- Temp: console/debug assign role + force shared owner for local tests.

---

## Runtime monitoring note

- Launched: `C:\Program Files (x86)\Steam\steamapps\common\Lambda Wars\lambdawars.exe`
- Window title `Lambda Wars` was on secondary display (~x=2547), outside computer-use primary canvas.
- To monitor in-session: move game to primary monitor, or run windowed on primary; then sandbox + `wars_abi controlunit` can smoke-test possession.

---

## Suggested prototype order (risk-first)

1. **Shared owner + auto-possess starter** on a throwaway Frontline/sandbox hybrid.  
2. **Personal FP field** + 1 FP / 5 kills counter.  
3. **Camera lock** experiment (operate stub or respawn wait).  
4. Morph between two `unit_cpt_*` sharing class; replace path for one regular unit.  
5. Operate-building vertical slice on barracks.  
6. Full Destroy-HQ win gamerules + limits.

---

## Blockers / non-blockers

**Not blocked:** mode shell, possession, shared owner, FP counters (with new storage), morph-within-class, replace spawn, garrison tweaks, dropship ability reuse, unit_limits, techrequirements.

**Needs design/engineering care (not “can’t”):** locked RTS camera, operate-building UX, personal vs owner FP accounting, captain vs commander selection rules, cover-duck.

**Don’t attempt:** true morph across incompatible entity classes via `SetUnitType` alone.
