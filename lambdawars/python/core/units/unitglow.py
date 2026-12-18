"""Client-side unit team-color glow manager.

Culls expensive studio outline glows for FOW / off-screen units, and when many
units are on screen swaps occluded studio glows for cheap screen-space markers.
"""
from _entities import PyHandle, CBaseHandle
from srcbase import Color, MASK_SOLID_BRUSHONLY, COLLISION_GROUP_NONE
from srcbuiltins import RegisterTickMethod, UnregisterTickMethod, IsTickMethodRegistered
from gameinterface import ConVar, FCVAR_ARCHIVE
from utils import (GetVectorInScreenSpace, ScreenWidth, ScreenHeight, MainViewOrigin,
                   UTIL_TraceLine, trace_t)
from materials import glowobjectmanager
from core.dispatch import receiver
from core.signals import postlevelshutdown

cl_unit_glow_max_studio = ConVar(
    'cl_unit_glow_max_studio', '100', FCVAR_ARCHIVE,
    'Max on-screen units that keep studio outline glow; above this, occluded units use cheap sprites.')
cl_unit_glow_cull = ConVar(
    'cl_unit_glow_cull', '1', FCVAR_ARCHIVE,
    'Cull unit team-color glow for fog-of-war and off-screen units.')
cl_unit_glow_update = ConVar(
    'cl_unit_glow_update', '0.1', FCVAR_ARCHIVE,
    'Seconds between unit glow visibility updates.')
GLOW_MODE_NONE = 0
GLOW_MODE_STUDIO = 1
GLOW_MODE_SPRITE = 2
GLOW_UPDATE_BATCH_SIZE = 100

_HandleGet = PyHandle.Get
_HandleToInt = CBaseHandle.ToInt

# Keyed by immutable CBaseHandle.ToInt() so lookups avoid PyHandle.__getattribute__
# and stay valid even after an entity is destroyed. Values are weak PyHandles.
_wanted = {}
_modes = {}
_glowidx = {}
_sprite_set = {}
_sprite_units = []
_trace = trace_t()

# Time-slicing state across ticks when len(_wanted) > GLOW_UPDATE_BATCH_SIZE.
_pass_keys = []
_pass_cursor = 0
_pass_onscreen = 0
_last_use_sprites = False


def _UnwrapUnit(unit):
    if isinstance(unit, PyHandle):
        return unit, _HandleGet(unit)
    if not unit:
        return None, None
    return unit.GetHandle(), unit


def _ClearStudioGlow(key, unit):
    idx = _glowidx.pop(key, None)
    if idx is None and unit:
        idx = getattr(unit, 'glowidx', None)
    if idx is not None:
        glowobjectmanager.UnregisterGlowObject(idx)
        if unit:
            unit.glowidx = None


def _SetStudioGlow(key, unit):
    _ClearStudioGlow(key, unit)
    idx = glowobjectmanager.RegisterGlowObject(
        unit, unit.GetTeamColor(), 0.7, True, True, -1)
    _glowidx[key] = idx
    unit.glowidx = idx


def _ApplyMode(key, unit, mode):
    prev = _modes.get(key, GLOW_MODE_NONE)
    if prev == mode:
        if mode == GLOW_MODE_STUDIO and unit:
            idx = _glowidx.get(key)
            if idx is not None:
                glowobjectmanager.SetColor(idx, unit.GetTeamColor())
        return

    if prev == GLOW_MODE_STUDIO:
        _ClearStudioGlow(key, unit)

    if mode == GLOW_MODE_NONE:
        _modes.pop(key, None)
    else:
        _modes[key] = mode
        if mode == GLOW_MODE_STUDIO and unit:
            _SetStudioGlow(key, unit)


def SetWanted(unit, wanted):
    """Register or unregister a unit that wants team-color glow.

    Args:
        unit: Unit entity or PyHandle.
        wanted (bool): Whether team-color glow is enabled for this unit.
    """
    global _sprite_units
    handle, ent = _UnwrapUnit(unit)
    if handle is None:
        if not wanted and ent:
            idx = getattr(ent, 'glowidx', None)
            if idx is not None:
                glowobjectmanager.UnregisterGlowObject(idx)
                ent.glowidx = None
            ent._unitglow_wanted = False
        return

    key = _HandleToInt(handle)
    if wanted:
        _wanted[key] = handle
        if ent:
            ent._unitglow_wanted = True
        _EnsureTick()
        # Provisional studio glow until the next cull tick (avoids O(n^2) on mass spawn).
        if ent and (not cl_unit_glow_cull.GetBool() or
                    len(_wanted) <= cl_unit_glow_max_studio.GetInt()):
            _ApplyMode(key, ent, GLOW_MODE_STUDIO)
    else:
        _wanted.pop(key, None)
        if ent:
            ent._unitglow_wanted = False
        _ApplyMode(key, ent, GLOW_MODE_NONE)
        if _sprite_set.pop(key, None) is not None:
            _sprite_units = list(_sprite_set.values())
        if not _wanted and IsTickMethodRegistered(UpdateGlowVisibility):
            UnregisterTickMethod(UpdateGlowVisibility)


def _EnsureTick():
    _EnsureHud()
    if not IsTickMethodRegistered(UpdateGlowVisibility):
        interval = max(0.05, cl_unit_glow_update.GetFloat())
        RegisterTickMethod(UpdateGlowVisibility, interval)


def _ResetPass():
    global _pass_keys, _pass_cursor, _pass_onscreen
    _pass_keys = []
    _pass_cursor = 0
    _pass_onscreen = 0


def UpdateGlowVisibility():
    global _sprite_units, _pass_keys, _pass_cursor, _pass_onscreen, _last_use_sprites

    handle_get = _HandleGet
    apply_mode = _ApplyMode
    wanted = _wanted
    sprite_set = _sprite_set

    if not cl_unit_glow_cull.GetBool():
        # Pass-through: always studio glow when cull is disabled.
        _ResetPass()
        _last_use_sprites = False
        for key, handle in list(wanted.items()):
            unit = handle_get(handle)
            if not unit or not unit.IsAlive():
                wanted.pop(key, None)
                apply_mode(key, unit, GLOW_MODE_NONE)
                continue
            if unit.IsDormant():
                apply_mode(key, unit, GLOW_MODE_NONE)
                continue
            apply_mode(key, unit, GLOW_MODE_STUDIO)
        if sprite_set:
            sprite_set.clear()
            _sprite_units = []
        if not wanted and IsTickMethodRegistered(UpdateGlowVisibility):
            UnregisterTickMethod(UpdateGlowVisibility)
        return

    batch_size = GLOW_UPDATE_BATCH_SIZE
    sliced = len(wanted) > batch_size
    if sliced:
        if _pass_cursor >= len(_pass_keys):
            _pass_keys = list(wanted.keys())
            _pass_cursor = 0
            _pass_onscreen = 0
        end = min(_pass_cursor + batch_size, len(_pass_keys))
        keys_to_check = _pass_keys[_pass_cursor:end]
        _pass_cursor = end
    else:
        _ResetPass()
        keys_to_check = list(wanted.keys())

    margin = 48
    min_x = -margin
    max_x = ScreenWidth() + margin
    min_y = -margin
    max_y = ScreenHeight() + margin
    get_screen = GetVectorInScreenSpace
    sprites_dirty = False

    candidates = []
    for key in keys_to_check:
        handle = wanted.get(key)
        if handle is None:
            continue
        unit = handle_get(handle)
        if not unit or not unit.IsAlive():
            wanted.pop(key, None)
            apply_mode(key, unit, GLOW_MODE_NONE)
            if sprite_set.pop(key, None) is not None:
                sprites_dirty = True
            continue

        if unit.IsDormant():
            apply_mode(key, unit, GLOW_MODE_NONE)
            if sprite_set.pop(key, None) is not None:
                sprites_dirty = True
            continue

        try:
            in_fow = unit.IsInFOW()
        except Exception:
            in_fow = False

        if in_fow:
            apply_mode(key, unit, GLOW_MODE_NONE)
            if sprite_set.pop(key, None) is not None:
                sprites_dirty = True
            continue

        origin = unit.WorldSpaceCenter()
        success, x, y = get_screen(origin)
        if not success or not (min_x <= x <= max_x and min_y <= y <= max_y):
            apply_mode(key, unit, GLOW_MODE_NONE)
            if sprite_set.pop(key, None) is not None:
                sprites_dirty = True
            continue

        candidates.append((key, handle, unit, origin))

    max_studio = max(0, cl_unit_glow_max_studio.GetInt())
    if sliced:
        _pass_onscreen += len(candidates)
        use_sprites = _last_use_sprites or (_pass_onscreen > max_studio)
    else:
        use_sprites = len(candidates) > max_studio
        _last_use_sprites = use_sprites

    if use_sprites:
        view_origin = MainViewOrigin()
        trace_line = UTIL_TraceLine
        trace = _trace
        for key, handle, unit, origin in candidates:
            trace_line(view_origin, origin, MASK_SOLID_BRUSHONLY, unit, COLLISION_GROUP_NONE, trace)
            if trace.fraction < 1.0:
                apply_mode(key, unit, GLOW_MODE_SPRITE)
                if key not in sprite_set:
                    sprite_set[key] = handle
                    sprites_dirty = True
            else:
                apply_mode(key, unit, GLOW_MODE_NONE)
                if sprite_set.pop(key, None) is not None:
                    sprites_dirty = True
    else:
        for key, handle, unit, origin in candidates:
            apply_mode(key, unit, GLOW_MODE_STUDIO)
            if sprite_set.pop(key, None) is not None:
                sprites_dirty = True

    if sliced and _pass_cursor >= len(_pass_keys):
        _last_use_sprites = _pass_onscreen > max_studio
        _ResetPass()

    if sprites_dirty:
        _sprite_units = list(sprite_set.values())

    if not wanted and IsTickMethodRegistered(UpdateGlowVisibility):
        UnregisterTickMethod(UpdateGlowVisibility)


_hud_helper = None


def _EnsureHud():
    """Create silhouette HUD after the client viewport exists (units load early)."""
    global _hud_helper
    if _hud_helper is not None:
        return

    try:
        from vgui import surface, GetClientMode, CHudElement, CHudElementHelper
        from vgui.controls import Panel

        if not GetClientMode() or not GetClientMode().GetViewport():
            return

        class HudUnitGlowSilhouettes(CHudElement, Panel):
            """Cheap through-wall team markers used when studio glow is over budget."""

            def __init__(self):
                CHudElement.__init__(self, 'HudUnitGlowSilhouettes')
                Panel.__init__(self, GetClientMode().GetViewport(), 'HudUnitGlowSilhouettes')
                self.SetPaintEnabled(True)
                self.SetKeyBoardInputEnabled(False)
                self.SetMouseInputEnabled(False)
                self.SetPaintBackgroundEnabled(False)

            def LevelInit(self):
                global _sprite_units, _last_use_sprites
                _sprite_set.clear()
                _sprite_units = []
                _last_use_sprites = False
                _ResetPass()

            def PerformLayout(self):
                super().PerformLayout()
                self.SetSize(ScreenWidth(), ScreenHeight())

            def Paint(self):
                if not _sprite_units:
                    return

                s = surface()
                handle_get = _HandleGet
                get_screen = GetVectorInScreenSpace
                for handle in _sprite_units:
                    unit = handle_get(handle)
                    if not unit or not unit.IsAlive() or unit.IsDormant():
                        continue

                    origin = unit.WorldSpaceCenter()
                    success, x, y = get_screen(origin)
                    if not success:
                        continue

                    color = unit.GetTeamColor()
                    r = int(color.x * 255)
                    g = int(color.y * 255)
                    b = int(color.z * 255)

                    # Soft outer marker + brighter core (through-wall silhouette).
                    radius = max(4, int(unit.CollisionProp().BoundingRadius2D() * 0.08))
                    radius = min(radius, 14)
                    cx, cy = int(x), int(y)

                    s.DrawSetColor(r, g, b, 70)
                    s.DrawFilledRect(cx - radius, cy - radius, cx + radius, cy + radius)
                    s.DrawSetColor(r, g, b, 200)
                    core = max(2, radius // 2)
                    s.DrawFilledRect(cx - core, cy - core, cx + core, cy + core)

        _hud_helper = CHudElementHelper(HudUnitGlowSilhouettes())
    except Exception:
        # Viewport may not exist yet; retry on the next glow update.
        _hud_helper = None


@receiver(postlevelshutdown)
def _OnLevelShutdown(**kwargs):
    global _sprite_units, _last_use_sprites
    if IsTickMethodRegistered(UpdateGlowVisibility):
        UnregisterTickMethod(UpdateGlowVisibility)
    for key, handle in list(_wanted.items()):
        unit = _HandleGet(handle)
        _ApplyMode(key, unit, GLOW_MODE_NONE)
    for idx in list(_glowidx.values()):
        glowobjectmanager.UnregisterGlowObject(idx)
    _wanted.clear()
    _modes.clear()
    _glowidx.clear()
    _sprite_set.clear()
    _sprite_units = []
    _last_use_sprites = False
    _ResetPass()
