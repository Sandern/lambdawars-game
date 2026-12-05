# Handoff: possession camera, voice, and 3rd-person aim

Written 2026-11-13 for a new agent on another PC. This chat is not stored in either git repo. Cursor transcripts live only on the machine that ran them (`%USERPROFILE%\.cursor\projects\...\agent-transcripts`). There is no `AGENTS.md` and no `.cursor/rules` in these repos.

## What to copy

Two checkouts, side by side:

- Game: `D:\Lambda Wars Dev\lambdawars-game`, branch `lw_1.4-captains_and_commanders`. This branch matches `origin/lw_1.4-captains_and_commanders`. A pull gets the game-side work, including the crosshair, zoom, and twitch fixes in commit `4dd75fbb`, and the later CFG / Frontline / binary commit `b0b5d870`.
- Engine: `D:\Lambda Wars Dev\lambdawars`, branch `lw_1.4-fps_movement_and_camera`. The tip is `75f36eaad`, the same commit as `develop`. **Every engine change from this work is uncommitted.** A pull or a fresh clone of this branch does not contain it. Copy the dirty working tree, or commit it on this PC before switching.

`recast-update` is a separate local engine branch, one commit ahead (`1450784dc`, Recast 1.6). It is not part of the FPS branch and was not pushed. Do not bring those libraries back onto `lw_1.4-fps_movement_and_camera`. The FPS branch links the original Recast/Detour libs. `LNK4099` for `recast.pdb` is expected.

## How the user wants an agent to work

The user designs and codes Frontline themselves. Explain systems. Change code when they report a bug or ask for a specific change. Do not commit, push, or edit Steam VPKs unless they ask.

Files whose header says Valve Corporation stay untouched. New mechanics go in a separate file whose first line is `Lambda AI Works`. A one-line call from a Sandern / Lambda Wars file is fine when that function is the only place the engine will call. Readability for a human matters more than folding the change into an existing function.

Do not restore these, even if an old note suggests them:

- Moving the player pawn onto the possessed unit (`SetAbsOrigin` follow).
- A `CalcView` override on the wars player.
- `ResolveShallowEmbed` on the server `GroundMove` / `UnitTryMove` path. That made every RTS unit snap backward. The client-only copy is the one that stays.
- Splitting `UserCmd` into two methods. Prediction skipping is the `during_predicted_usercmd` decorator in `basecombat.py`.
- Retuning VOIP distance or the fade curve. Default `sv_lwvoip_distance` is `2000`. The user picked that after testing.
- Rebuilding or deleting `python/pythonlib_dir`. It is a generated VPK source tree and was staged by accident. Leave it untracked.
- Resaving `lambdawars_english.txt` as UTF-8. Valve localization files stay UTF-16 LE with BOM.
- Implementing the Frontline mode shell, spectator join, an unstuck rewrite, strider fire-rate, or dog ally-damage. Frontline notes in `docs/design/` are design only, and that folder is untracked.

Python here is 3.4. A later move to 3.9 or 3.10 is deferred.

## What already works

Possession uses the engine `thirdpersonshoulder` camera. The pawn stays at the strategic camera. `EyePosition()` on the wars player returns the controlled unit's eyes, so the shoulder camera and voice use the unit without moving the pawn.

**Camera distance.** `cam_idealdist` is the live distance (default 150, clamped 30–200 by `c_mindistance` / `c_maxdistance`). There is no `c_thirdpersondist`. `c_thirdpersonshoulderdist` only copied into `cam_idealdist` when shoulder mode toggled on, and possessing toggles it, so both cvars looked dead. The collision trace also started at the pawn, hit the world immediately, and crushed the distance. `possession_camera.cpp` runs after `CInput::CAM_Think`, eases toward `cam_idealdist`, and traces from the unit eyes while ignoring the player and the unit. A change callback on `c_thirdpersonshoulderdist` copies that value into `cam_idealdist`. Raise `c_maxdistance` to go past 200. Shoulder framing (offset, height, aim distance) is set from `controlunit.py` and should be left alone.

**Crosshair.** Shots leave `Weapon_ShootPosition()` along `m_fEyePitch` / `m_fEyeYaw`. While possessed, `basehuman.py` sets those from `cmd.viewangles` before the base command runs, because the attack happens inside that call. The stock crosshair is locked to screen center. `ClientModeSDK::ShouldDrawCrosshair` hides it during third-person possession, and `possession_crosshair.cpp` draws the same plus on the aim-ray hit. Right mouse (first person) keeps the stock center crosshair.

**Zoom.** Hold right mouse (`IN_ATTACK2`) while possessing. `ApplyPossessionZoom` eases the shoulder camera toward the aim point, turns to face it, and narrows FOV toward 30. Travel is capped at 480 units and stops 96 units short of the hit. Release eases back. It stays in third person. The old ability-target right-click path that called `CAM_ToFirstPerson` was removed because it switched to the viewmodel and crashed on a bad function name.

**Muzzle.** Two flashes played. The one on the body is the first-person / viewmodel muzzle: the viewmodel is parked at the unit's eyes, so its particle draws on the chest while the gun's own flash is at the barrel. While a commander exists, `SendViewModelAnim` does not play that sequence, `Operator_FrameUpdate` does not advance the viewmodel, and `CUnitBase::DoMuzzleFlash` does not call the commander's viewmodel flash. On the client, `DispatchMuzzleEffect` drops `isFirstPerson` while carrying the weapon in third person, and `SilencePossessionViewModels` keeps the viewmodels from playing a fire sequence. The unit muzzle (`DispatchMuzzleEffect(..., False)` in `basehuman.py`, and `AE_NPC_MUZZLEFLASH` on the world model) stays. The viewmodel muzzle should still exist if they are truly in first person.

**Voice.** One engine voice stream per player. `+voicerecord` (mouse5) is team chat. `+lwvoip` / `-lwvoip` (mouse4) is proximity from the controlled unit, enemies included, and does not fall through to team chat when no unit is held. The client sets a flag and tells the server; the server refreshes the mask with `GetVoiceGameMgr()->Update(1.0)` and only then sends `lwvoip_go`, which starts the mic if the key is still held. Distance is `sv_lwvoip_distance` (`FCVAR_REPLICATED|FCVAR_NOTIFY`, not archived). Hearing is `Wars_EvaluateProximityVoice` in `proximity_voice.cpp`. `CanPlayerHearPlayer` in `hl2wars_gamerules.cpp` still sets `bProximity = false` first, because Valve reuses that flag. `sv_alltalk 1` makes everyone hear everyone. The sound origin is the unit's `WorldSpaceCenter`. Fade, for voice channels only: loud for the inner 25% of the distance, then a squared fade out to a far quiet distance. Do not retune it. `GetSoundSpatialization` lives in `proximity_voice_client.cpp`, not in `c_hl2wars_player.cpp`.

**Facing.** `m_fEyeYaw` is not networked. `m_angRotation.y` is. On the client, `UpdateClientSideAnimation` copies eye yaw from `EyeAngles()` unless the commander is the local player, so other players see the possessed unit turn.

**Animations.** On the owning client, predicted speed dropped under 10 between commands and `CalcMainActivity` restarted idle on top of run. Shooting made it obvious because combat maps idle to `ACT_IDLE_AIM_AGITATED`. `UnitAnimState::GetSmoothedXYSpeed()` holds the last real speed for 0.15s on the client. The members `m_flMoveIntentTime` and `m_flMoveIntentSpeed` must stay in `unit_animstate.h` or the client fails with C2065. `DoAnimation` skips adding the possessing player as a recipient when the event is already inside a predicted command (`gpGlobals.maxClients > 1` and `_inpredictedusercmd`). Singleplayer does not predict, so the event is still delivered there.

**Ground hitch.** A 2-unit downward trace that starts solid was clearing ground, then `UnitTryMove` zeroed velocity. The stand-up (`ResolveShallowEmbed` and the startsolid retrace) is `#ifdef CLIENT_DLL` only, inside `CategorizePosition` and `AirMove`. Server `GroundMove` and `UnitTryMove` are the original path. The user confirmed the backward RTS twitch came from the server DLL after the stand-up was put on that path.

**Stun while possessed.** After status-effect think, if `controllerplayer` is set, `stunned` is synced from the effect. `UserCmd` zeroes movement and returns when stunned, after button edges and before the direct-control cast lock.

## Where the new code lives

Engine, new files, header `Lambda AI Works`:

- `src/game/client/lambdawars/possession_camera.cpp` / `.h` — distance fix, viewmodel silence, right-click zoom.
- `src/game/client/lambdawars/possession_crosshair.cpp` / `.h` — aim-point crosshair.
- `src/game/client/lambdawars/proximity_voice_client.cpp` — keybinds and `GetSoundSpatialization`. Named with `_client` so the obj does not collide with the shared one.
- `src/game/shared/lambdawars/proximity_voice.cpp` / `.h` — distance cvar, `lwvoip` command, hear/deny test.

Hooks that stay one call site in an existing file:

- `hl2wars_in_camera.cpp` `CAM_Think`: `FixPossessionCameraDistance`, then `SilencePossessionViewModels`, when a unit is controlled.
- `clientmode_wars.cpp`: `ShouldDrawCrosshair` and `OverrideView` → `ApplyPossessionZoom`.
- `hl2wars_gamerules.cpp`: `Wars_EvaluateProximityVoice` inside the existing hear test.
- `hl2wars_player.cpp`: `Wars_HandleProximityVoiceCommand` at the start of `ClientCommand`.

Game Python that belongs with this, already in the pushed branch:

- `lambdawars/python/core/units/basehuman.py` — possessed aim uses `cmd.viewangles` before `super().UserCmd`.
- `lambdawars/python/core/abilities/target.py` — right mouse no longer forces first person.
- `lambdawars/python/core/units/basecombat.py` — `during_predicted_usercmd`.
- `lambdawars/python/core/units/base.py` — `DoAnimation` recipient skip.
- `lambdawars/python/wars_game/abilities/powers/controlunit.py` — per-unit shoulder offset / aimdist / height. It does not set distance and does not move the pawn.

`wars_client.vcxproj` and `wars_server.vcxproj` (and their filters) list the new cpp files. They also contain older `/FORCE:MULTIPLE` and `vs2015_crt_compat.cpp` entries. Leave those. `vs2015_crt_compat.cpp` is wrapped in `_MSC_VER >= 1900` and is a no-op on VS 2013.

Valve files that were patched for VS2015 and then restored, and must stay restored: `in_camera.cpp`, `viewrender.cpp`, `baseanimating.cpp` (server), `memoverride.cpp`, `fmtstr.h`, `ivscript.h`, `voice_gamemgr.cpp` / `.h`. `srcpy_boostpython.h` still has a Sandern-file VS2015 typeid shim. Leave it.

## Build

Visual Studio 2013 is installed at `D:\VS Studio`, not under Program Files. Toolset `v120_xp`. Solution `lambdawars\src\lambdawars.sln` is VS2010 format. Build Release | Win32 with:

```
& "C:\Program Files (x86)\MSBuild\12.0\Bin\MSBuild.exe" "D:\Lambda Wars Dev\lambdawars\src\lambdawars.sln" "/t:client;server" /p:Configuration=Release /p:Platform=Win32 /m /nologo /v:minimal "/clp:ErrorsOnly;Summary"
```

Success is exit 0, `wars_client.vcxproj -> ...\client.dll`, `wars_server.vcxproj -> ...\server.dll`, and `1 file(s) copied.` The post-build step copies both DLLs and PDBs to:

`C:\Program Files (x86)\Steam\SteamApps\common\Lambda Wars\lambdawarsdev\bin`

The game keeps the old DLLs mapped until a full restart. Python changes need a map restart or a game restart, not a C++ rebuild. Do not point the link at a VS2015 `libcef_dll_wrapper`. A pre-existing `SyntaxWarning` (`tier is not 0`) is not this work.

Last DLLs copied from this PC after the muzzle and zoom changes: `client.dll` 20136448 bytes at 2026-11-12 06:46, `server.dll` 19485184 bytes at 2026-11-12 06:49. The other PC needs a rebuild from the copied sources, or those binaries copied by hand.

## Binds

`config_rts.cfg` and `config_fps.cfg` bind mouse4 to `+lwvoip` and mouse5 to `+voicerecord`. `config.cfg` may still have `cl_active_config` set to `config_rts`. Exec the cfg or restart so the binds load.

## Frontline, only so it is not rebuilt by accident

Design lives in untracked `docs/design/commander_captains_mode.md` (revised 2026-11-10). The user has not asked to implement it. Short version, if they ask later: an HQ is operated by exactly one captain. The commander is a captain who spawns already operating the first HQ and leaves through an HQ ability, not Space. Other captains get an RTS seat by building their own HQ. A building someone else is operating cannot be selected. Only a player-controlled `unit_cpt_engineer` constructs an HQ. Shared owner-number milestone points pay every player of that owner who is in RTS mode at payout. Every built HQ counts for the destroy-HQ win. Lobby cap stays 1 commander + 3 additional captains.

## Still open

The user has not confirmed, after the last DLL, that the body muzzle is gone or that the zoom feels right. Treat those as the last changes they were about to test. Do not start a new pass on camera distance, voice fade, idle/run mixing, or the server movement path unless they say that problem is back.
