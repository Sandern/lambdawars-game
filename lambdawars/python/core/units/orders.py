"""Order system for Lambda Wars units.

Provides order classes and management for unit commands including move,
attack, and ability orders.
"""
from srcbuiltins import RegisterTickMethod, UnregisterTickMethod
from vmath import vec3_origin, vec3_angle, Vector
from operator import itemgetter
from math import ceil, sqrt
from gameinterface import ConVar, FCVAR_CHEAT, FCVAR_REPLICATED, FCVAR_ARCHIVE
from particles import *

from core.dispatch import receiver
from core.signals import pre_orderunits, post_orderunits, prelevelshutdown, prelevelinit
from core.decorators import clientonly
from core.util.units import UnitProjector

from navmesh import GetHidingSpotsInRadius

if isclient:
    from . rallyline import FXRallyLine
    from entities import C_HL2WarsPlayer
    
coverspotsearchradius = 320.0
coverspotsearchradiushover = 70.0
coverspotsearchmaxunits = 15

# Spread big army move issuance across ticks to avoid Networking/VGUI spikes.
wars_order_batch_size = ConVar(
    'wars_order_batch_size', '16', FCVAR_ARCHIVE | FCVAR_REPLICATED,
    'Units to issue group-move orders to per tick (closest to landmark first). 0 = all at once.')

_pending_move_batches = []
_order_batch_tick_registered = False


def _ClearPendingMoveBatches():
    """Drop unfinished staggered move batches (superseded by a new order)."""
    global _pending_move_batches, _order_batch_tick_registered
    _pending_move_batches = []
    if _order_batch_tick_registered:
        try:
            UnregisterTickMethod(_ProcessPendingMoveBatches)
        except Exception:
            pass
        _order_batch_tick_registered = False


def _ProcessPendingMoveBatches():
    """Apply the next chunk of a staggered group move order."""
    global _order_batch_tick_registered
    if not _pending_move_batches:
        if _order_batch_tick_registered:
            UnregisterTickMethod(_ProcessPendingMoveBatches)
            _order_batch_tick_registered = False
        return

    batch_size = wars_order_batch_size.GetInt()
    if batch_size <= 0:
        batch_size = 10 ** 9

    pending = _pending_move_batches[0]
    order = pending['order']
    items = pending['items']
    chunk = items[:batch_size]
    pending['items'] = items[batch_size:]

    for unit, target_pos in chunk:
        if not unit or not getattr(unit, 'IsAlive', lambda: False)():
            continue
        order.ExecuteUnitForPosition(unit, target_pos)

    if not pending['items']:
        _pending_move_batches.pop(0)

    if not _pending_move_batches and _order_batch_tick_registered:
        UnregisterTickMethod(_ProcessPendingMoveBatches)
        _order_batch_tick_registered = False


def _EnqueueMoveBatch(order, items):
    """Queue remaining (unit, pos) pairs; keep the GroupMoveOrder instance alive."""
    global _order_batch_tick_registered
    if not items:
        return
    _pending_move_batches.append({'order': order, 'items': list(items)})
    if not _order_batch_tick_registered:
        RegisterTickMethod(_ProcessPendingMoveBatches, 0.0)
        _order_batch_tick_registered = True
            
# Cover spot shower
if isclient:
    curspots = dict()
    curspotshover = dict()
    
    @receiver(prelevelshutdown)
    def OnPreLevelShutdown(**kwargs):
        ClearAllSpots()
        UnregisterTickMethod(UpdateHidingSpots)
        _ClearPendingMoveBatches()
        
    @receiver(prelevelinit)
    def OnPreLevelInit(**kwargs):
        RegisterTickMethod(UpdateHidingSpots, 0.2)
        PrecacheParticleSystem('unit_cover')
        PrecacheParticleSystem('unit_cover_over')
    
    def GetSpotOrigin(hidespots, id):
        for hs in hidespots:
            if hs[0] == id:
                return hs[1]
        return vec3_origin
        
    def ClearSpots(spots, deletespots):
        """Stop particle effects for spot ids that should be removed."""
        for key in deletespots:
            spots[key].StopEmission(False, True, False, True)
            del spots[key]
        
    def ClearAllSpots():
        """Remove all currently active cover-spot particle effects."""
        ClearSpots(curspots, list(curspots.keys()))
        ClearSpots(curspotshover, list(curspotshover.keys()))
        
    def CreateNewSpots(spots, hidespots, newspots, effectname):
        """Spawn particle effects for the new hiding spot ids."""
        for key in newspots:
            size = Vector(12, 12, 12)
            spots[key] = CNewParticleEffect.Create(None, effectname)
            spots[key].SetControlPoint(0, GetSpotOrigin(hidespots, key))
            spots[key].SetControlPoint(1, Vector(1, 1, 0))
            spots[key].SetControlPoint(2, size)
            
    def UpdateHidingSpots():
        """Tick handler that tracks nearby cover spots while issuing orders."""
        player = C_HL2WarsPlayer.GetLocalPlayer()
        selection = player.GetSelection() if player else []
        if (not player or len(selection) > coverspotsearchmaxunits or 
                not player.IsStrategicModeOn()):
            ClearAllSpots()
            return
            
        unit = selection[0] if selection else None
        
        curkeys = set(curspots.keys())
        curkeyshover = set(curspotshover.keys())

        hidespots = GetHidingSpotsInRadius(player.GetMouseData().endpos+Vector(0, 0, 48.0), coverspotsearchradius,
                                           unit, False)
        hidespotshover = GetHidingSpotsInRadius(player.GetMouseData().endpos+Vector(0, 0, 48.0),
                                                coverspotsearchradiushover, unit, False)
        #ndebugoverlay.Cross3D(player.GetMouseData().endpos+Vector(0,0,64.0), 64.0, 255, 0, 0, False, 1.0)
        
        ids = set(map(itemgetter(0), hidespots))
        idshover = set(map(itemgetter(0), hidespotshover))
        
        deletekeys = curkeys - ids - idshover
        deletekeyshover = curkeyshover - idshover
        newkeys = ids - curkeys
        newkeyshover = idshover - curkeyshover
        
        ClearSpots(curspots, deletekeys)
        ClearSpots(curspotshover, deletekeyshover)
            
        CreateNewSpots(curspots, hidespots, newkeys, 'unit_cover')
        CreateNewSpots(curspotshover, hidespotshover, newkeyshover, 'unit_cover_over')

if isclient:
    # Rally line methods
    class OrderRallyLine(FXRallyLine):
        def __init__(self, prevorder, nextorder, rallylinemat='vgui/rallyline'):
            """Create a rally line between two orders for HUD visualization."""
            self.nextorder = nextorder
            
            super().__init__(rallylinemat, Vector(1, 1, 1), 
                    prevorder.position, nextorder.position,
                    ent1=prevorder.target, ent2=nextorder.target)

class Order(object):
    """Base class for unit orders.
    
    Represents a command given to a unit such as move, attack, or use ability.
    """
    def __init__(self, type=0, position=vec3_origin, angle=vec3_angle, 
                       target=None, selection=[], originalposition=None, repeat=False):
        """Create a new Order object for a unit.
        
        Kwargs:
           type (int): The type of order (Move, attack, ability)
           position (Vector): Target position (if used)
           angle (QAngle): Unit arrival facing direction (if used)
           target (Entity): Target entity of this Order (if used)
           selection (list): The selection of the player during issuing the order
           originalposition (Vector): The original position ordered by the player.
                                      Units may modify the position to avoid cluttering to the same
                                      target position when moving.
           repeat (bool): If this order is repeated or not. This is used for patrolling.
        """
        super().__init__()
        self.type = type
        self.position = position
        self.originalposition = position if not originalposition else originalposition
        self.angle = angle
        self.target = target
        self.selection = selection
        self.repeat = repeat
       
    def __str__(self):
        """Get string representation of the order."""
        return '<unit: %s, order type %s, ability: %s, repeat: %s>' % (self.unit, self.type, self.ability, self.repeat)
        
    def AllowAutoCast(self, unit):
        """Check if auto-cast is allowed for this order.
        
        Args:
            unit: Unit entity.
            
        Returns:
            bool: True if auto-cast is allowed, False otherwise.
        """
        if self.ability:
            return self.ability.AllowAutoCast(unit)
        return False
        
    def Remove(self, dispatchevent=True, allowrepeat=False):
        """Remove the order from the owning unit.
        
        No-op in case no unit is attached.
        
        Args:
            dispatchevent (bool): Dispatch clear order event.
            allowrepeat (bool): Can be repeated (patrol code).
            
        Returns:
            bool: True if order was removed, False if no unit attached.
        """
        unit = self.unit
        if not unit:
            return False

        unit.ClearOrder(idx=unit.orders.index(self), dispatchevent=dispatchevent, allowrepeat=allowrepeat)
        return True
        
    def OnRemove(self):
        unit = self.unit
        if self.ability:
            self.ability.OnUnitOrderEnded(unit)
        if self.callback:
            self.callback(unit)
            
        self.DestroyRallyLine()
        
    def OnPrevOrderChanged(self, prevorder=None):
        """ Called when we think the previous order in the unit order queue changed.
            The previous order is None in case there is no such order. 
            
            The most "previous" order is the order currently being executed.
            The most "next" order is the last order in the queue.

            Kwargs:
                prevorder (Order): The previous order
        """
        self.DestroyRallyLine()

        unit = self.unit
        if isclient and unit.selected and len(unit.orders) > 1:
            while prevorder and not prevorder.position and not prevorder.target:
                idx = unit.orders.index(prevorder)
                if idx == 0:
                    prevorder = None
                else:
                    prevorder = unit.orders[idx-1]
                    
            if prevorder:
                self.CreateRallyLine(prevorder)
            elif unit.curorder == self:
                # Front order, connect line to unit
                self.rallyline = FXRallyLine(self.GetRallyLineMat(), Vector(1, 1, 1), 
                    vec3_origin, self.position, ent1=unit.GetHandle(), ent2=self.target)
                    
    @clientonly
    def GetRallyLineMat(self):
        rallylinemat = self.rallylinemat
        if self.ability and self.ability.rallylinemat:
            rallylinemat = self.ability.rallylinemat
        return rallylinemat
        
    @clientonly
    def DestroyRallyLine(self):
        if self.rallyline:
            self.rallyline.Destroy()
            self.rallyline = None
            
    @clientonly
    def CreateRallyLine(self, prevorder):
        if self.rallyline:
            return

        self.rallyline = OrderRallyLine(prevorder, self, rallylinemat=self.GetRallyLineMat())

    unit = None
    ability = None
    hidespot = None
    callback = None # Method called when the order is cleared
    repeat = False
    # Force face the arrival angle
    force_face_angle = False
    
    rallylinemat = 'vgui/rallyline'
    rallyline = None

    # Types
    ORDER_MOVE = 0
    ORDER_ENEMY = 1
    ORDER_ABILITY = 2

class OrderAttack(Order):
    rallylinemat = 'vgui/rallyline_attack'

class OrderAbility(Order):
    rallylinemat = 'vgui/rallyline_defend'

sv_formation_type = ConVar('sv_formation_type', '0', FCVAR_CHEAT | FCVAR_REPLICATED)

class GroupMoveOrder(UnitProjector):
    """ Group ordering code (formations) """
    def __init__(self, player, position, units=None, target=None, findhidespot=None):
        super().__init__(position, units)

        self.player = player
        self.target = target
        self.findhidespot = findhidespot

    def AddUnit(self, unit):
        """Add a unit to the formation list."""
        self.units.append(unit)

    def ComputeSquareFormation(self):
        """Compute positions arranged in a square grid centered on target point."""
        self.positions = []
        sizesqrt = int(ceil(sqrt(len(self.units))))
        hsizesqrt = int(sizesqrt/2)
        for i in range(sizesqrt):
            for j in range(sizesqrt):
                x = self.position.x + (i - hsizesqrt)*64.0
                y = self.position.y + (j - hsizesqrt)*64.0
                self.positions.append(Vector(x, y, self.position.z))

    def Apply(self):
        """Finalize target positions (and cover search) then execute move orders."""
        # Remove target if in selection
        if self.target in self.units:
            self.target = None

        # If we have no target, determine if the units should find cover
        if not self.target and self.findhidespot == None:
            hidespotshover = GetHidingSpotsInRadius(self.player.GetMouseData().groundendpos+Vector(0, 0, 48.0),
                                                    coverspotsearchradiushover, self.units[0] if self.units else None,
                                                    False)
            self.findhidespot = len(hidespotshover) > 0 and (len(self.units) <= coverspotsearchmaxunits)

        self.Execute()

    def IssueUnitMoves(self, pairs):
        """Issue moves closest-to-landmark first; spread big armies across ticks."""
        if not pairs:
            return

        landmark = self.position
        decorated = []
        for unit, target_pos in pairs:
            if not unit:
                continue
            origin = unit.GetAbsOrigin()
            dx = origin.x - landmark.x
            dy = origin.y - landmark.y
            decorated.append((dx * dx + dy * dy, unit, target_pos))
        decorated.sort(key=itemgetter(0))
        ordered = [(unit, target_pos) for _dist, unit, target_pos in decorated]

        batch_size = wars_order_batch_size.GetInt()
        if batch_size <= 0 or len(ordered) <= batch_size:
            for unit, target_pos in ordered:
                self.ExecuteUnitForPosition(unit, target_pos)
            return

        for unit, target_pos in ordered[:batch_size]:
            self.ExecuteUnitForPosition(unit, target_pos)
        # Keep this GroupMoveOrder alive via the pending batch until drained.
        _EnqueueMoveBatch(self, ordered[batch_size:])

    def ExecuteUnitForPosition(self, unit, target_pos):
        """Issue a move order for a single unit to the computed slot."""
        data = self.player.GetMouseDataRightPressed()
        angle = unit.CalculateArrivalAngle(data, self.player.GetMouseDataRightReleased())

        unit.MoveOrderInternal(target_pos, angle=angle, selection=self.units,
                               originalposition=self.position, target=self.target,
                               findhidespot=self.findhidespot, coverspotsearchradius=self.coverspotsearchradius)

    #: Coverspot search radius
    coverspotsearchradius = coverspotsearchradius

groupmoveorder = None
def AddToGroupMoveOrder(unit):
    """Append a unit to the current group move order, if one exists."""
    if groupmoveorder:
        groupmoveorder.AddUnit(unit)
        return True
    return False

@receiver(pre_orderunits)
def PreOrderUnits(player, **kwargs):
    """Create the group move order instance before processing commands."""
    global groupmoveorder
    # New order supersedes any unfinished staggered move batch.
    _ClearPendingMoveBatches()

    data = player.GetMouseDataRightPressed()
    
    target = None
    ent = data.ent
    if ent and ent.IsUnit() and ent.IsAlive():
        target = ent
    
    groupmoveorder = None
    
    # Allow the target entity to override the default group order instance
    if target and target.IsUnit():
        groupmoveorder = target.TargetOverrideGroupOrder(player, data)
    
    if not groupmoveorder:
        groupmoveorder = GroupMoveOrder(player, data.groundendpos, target=target)
    
@receiver(post_orderunits)
def PostOrderUnits(player, **kwargs):
    """Execute the group move order and play click feedback after issuing commands."""
    global groupmoveorder

    if groupmoveorder:
        # Apply may keep the instance alive in _pending_move_batches when staggering.
        groupmoveorder.Apply()
        groupmoveorder = None
    
    if isclient:
        data = player.GetMouseData()
        targetent = data.ent
        if targetent and targetent.IsUnit():
            DispatchParticleEffect('clicked_default', PATTACH_ABSORIGIN_FOLLOW, data.ent)
        else:
            DispatchParticleEffect('clicked_default', player.GetMouseData().endpos, vec3_angle)


@receiver(prelevelshutdown)
def OnPreLevelShutdownClearOrderBatches(**kwargs):
    _ClearPendingMoveBatches()
