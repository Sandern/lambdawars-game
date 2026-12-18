from srcbase import *
from vmath import *
from math import ceil
from entities import entity, Activity, CreateEntityByName
from fields import UpgradeField, SetField
from core.units import (UnitInfo, UnitBaseCombat as BaseClass, UnitBaseAirLocomotion,
                        EventHandlerAnimation, unitlistpertype)
from core.abilities import AbilityUpgradeValue, GetTechNode
from fow import FogOfWarMgr

if isserver:
    from core.units import UnitCombatAirNavigator, BaseAction
    from utils import ExplosionCreate
    from gameinterface import CPASAttenuationFilter
    from entities import CEntityFlame
    from unit_helper import TossGrenadeAnimEventHandler
import random


@entity('unit_mortar_synth', networked=True)
class UnitMortarSynth(BaseClass):
    aiclimb = False
    LocomotionClass = UnitBaseAirLocomotion
    gibmodelnames = [
        'models\Gibs\mortarsynth_gib_1.mdl',
        'models\Gibs\mortarsynth_gib_2.mdl',
        'models\Gibs\mortarsynth_gib_3.mdl',
        'models\Gibs\mortarsynth_gib_4.mdl',
        'models\Gibs\mortarsynth_gib_5.mdl',
    ]

    def Precache(self):
        super().Precache()
        if isserver:
            for gibmodelname in self.gibmodelnames:
                self.PrecacheModel(gibmodelname)
            self.PrecacheScriptSound('Weapon_Mortar.Single')

    if isserver:
        NavigatorClass = UnitCombatAirNavigator

        __firetimeout = 0.25
        grenadehandler = TossGrenadeAnimEventHandler("grenade_energy", 522)

        def StartRangeAttack(self, enemy):
            if (gpGlobals.curtime - self.nextattacktime) > self.__firetimeout:
                self.nextattacktime = gpGlobals.curtime - 0.001

            info = self.abilitiesbyname.get('mortarattack', None) or self.abilitiesbyname.get('overrun_mortarattack', None)
            if not info:
                return False

            while self.nextattacktime < gpGlobals.curtime and self.abilitycheckautocast.get(info.uid, False) and info.supportsautocast:
                attackinfo = self.unitinfo.AttackRange
                technode = GetTechNode('mortarsynth_upgrade', self.GetOwnerNumber())
                if technode.techenabled:
                    self.nextattacktime = gpGlobals.curtime + attackinfo.attackspeed + self.attackspeedboost - 0.001
                else:
                    self.nextattacktime = gpGlobals.curtime + attackinfo.attackspeed - 0.001
                self.DoAnimation(self.ANIM_RANGE_ATTACK1)
            return False

    def __init__(self):
        super().__init__()
        self.savedrop = 2048.0
        self.maxclimbheight = 256.0
        self.testroutestartheight = 2048.0

    def Spawn(self):
        super().Spawn()

        self.SetBloodColor(DONT_BLEED)
        self.locomotion.maxheight = 64.0
        self.locomotion.desiredheight = 64.0
        self.locomotion.flynoiserate = 5.0
        self.locomotion.flynoisez = 10.0

    events = dict(BaseClass.events)
    events.update({
        'ANIM_RANGE_ATTACK1': EventHandlerAnimation(Activity.ACT_RANGE_ATTACK1),
    })

    def MortarSynthAttack(self, event):
        if self.enemyorigin_abi:
            self.ThrowEnergyGrenade(self.enemyorigin_abi)
        elif self.enemy:
            self.ThrowEnergyGrenade(self.enemy.GetAbsOrigin())

    nextshoottime = 0

    def ThrowEnergyGrenade(self, origin):
        if FogOfWarMgr().PointInFOW(origin, self.GetOwnerNumber()):
            self.enemyorigin_abi = None
            return
        grenades = self.unitinfo.grenades
        if origin and not self.nextshoottime > gpGlobals.curtime:
            info = self.unitinfo.AttackRange
            vGrenadePos = Vector()
            self.GetAttachment("gun_attach", vGrenadePos)

            thrown = False
            for i in range(grenades):
                if grenades > 1:
                    position = Vector(random.randint(-90, 90), random.randint(-90, 90), 0)
                else:
                    position = vec3_origin
                grenade = self.grenadehandler.TossGrenade(self, vGrenadePos, origin + position, self.CalculateIgnoreOwnerCollisionGroup())
                if grenade:
                    thrown = True
                    grenade.damage = info.damage
                    grenade.damagetype = DMG_BLAST
                    grenade.damageradius = info.radiusdamage
                    grenade.SetThrower(self)
                    filter = CPASAttenuationFilter(self)
                    self.EmitSoundFilter(filter, self.entindex(), "Weapon_Mortar.Single")

            if thrown:
                info1 = self.abilitiesbyname.get('mortarattack', None) or self.abilitiesbyname.get('overrun_mortarattack', None)
                technode = GetTechNode('mortarsynth_upgrade', self.GetOwnerNumber())
                if technode.techenabled:
                    cooldown = info.attackspeed + self.attackspeedboost
                    self.nextshoottime = gpGlobals.curtime + cooldown
                    if info1:
                        info1.SetRecharge(info1, units=self, t=self.attackspeedboost)
                else:
                    cooldown = info.attackspeed
                    self.nextshoottime = gpGlobals.curtime + cooldown
                    if info1:
                        info1.SetRecharge(info1, units=self)
                if self.enemyorigin_abi:
                    self.nextattacktime = gpGlobals.curtime + cooldown - 0.001
        self.enemyorigin_abi = None

    def PreDetonate(self):
        self.SetThink(self.Explode)
        self.SetNextThink(gpGlobals.curtime + 0.1)

    def Explode(self):
        self.takedamage = DAMAGE_NO
        ExplosionCreate(self.WorldSpaceCenter(), self.GetLocalAngles(), self, 1, 128, True)

        # Remove myself a frame from now to avoid doing it in the middle of running AI
        self.SetThink(self.SUB_Remove)
        self.SetNextThink(gpGlobals.curtime)

        nGib = random.randint(2, len(self.gibmodelnames))
        for i in range(nGib):
            self.ThrowGibs(i)

    def ThrowGibs(self, i):
        vecAbsMins = Vector()
        vecAbsMaxs = Vector()
        self.CollisionProp().WorldSpaceAABB(vecAbsMins, vecAbsMaxs)

        vecNormalizedMins = Vector()
        vecNormalizedMaxs = Vector()
        self.CollisionProp().WorldToNormalizedSpace(vecAbsMins, vecNormalizedMins)
        self.CollisionProp().WorldToNormalizedSpace(vecAbsMaxs, vecNormalizedMaxs)

        vecAbsPoint = Vector()
        self.CollisionProp().RandomPointInBounds(vecNormalizedMins, vecNormalizedMaxs, vecAbsPoint)

        # Throw a flaming, smoking chunk.
        pChunk = CreateEntityByName("gib")
        pChunk.SetBloodColor(DONT_BLEED)

        vecSpawnAngles = QAngle()
        vecSpawnAngles.Random(-90, 90)
        pChunk.SetAbsOrigin(vecAbsPoint)
        pChunk.SetAbsAngles(vecSpawnAngles)

        pChunk.Spawn(self.gibmodelnames[i], random.uniform(6.0, 8.0))
        pChunk.SetOwnerEntity(self)
        pChunk.SetCollisionGroup(COLLISION_GROUP_DEBRIS)
        pPhysicsObject = pChunk.VPhysicsInitNormal(SOLID_VPHYSICS, pChunk.GetSolidFlags(), False)

        # Set the velocity
        if pPhysicsObject:
            pPhysicsObject.EnableMotion(True)
            vecVelocity = Vector()

            angles = QAngle()
            angles.x = random.uniform(-20, 20)
            angles.y = random.uniform(0, 360)
            angles.z = 0.0
            AngleVectors(angles, vecVelocity)

            vecVelocity *= random.uniform(300, 900)
            vecVelocity += self.GetAbsVelocity()

            angImpulse = RandomAngularImpulse(-180, 180)

            pChunk.SetAbsVelocity(vecVelocity)
            pPhysicsObject.SetVelocity(vecVelocity, angImpulse)

        pFlame = CEntityFlame.Create(pChunk, False)
        if pFlame != None:
            pFlame.SetLifetime(pChunk.lifetime)

    def RepairStep(self, intervalamount, repairhpps):
        if self.health >= self.maxhealth:
            return True

        # Cap speed at four or more workers
        n = len(self.constructors)
        if n > 1:
            intervalamount *= (1 + ((n - 1) ** 0.5)) / n

        self.health += int(ceil(intervalamount * repairhpps))
        self.health = min(self.health, self.maxhealth)
        if self.health >= self.maxhealth:
            return True
        return False

    def NeedsUnitConstructing(self, unit=None):
        return True

    repairable = True
    constructors = SetField(networked=True, save=False)
    constructability = 'combine_repair'
    if isserver:
        class BehaviorGenericClass(BaseClass.BehaviorGenericClass):
            class ActionDie(BaseAction):
                def OnStart(self):
                    # Will remove the unit after explode:
                    self.outer.PreDetonate()

        aetable = {
            'AE_SYNTH_MORTAR_FIRE': MortarSynthAttack,
        }
    maxspeed = UpgradeField(value=112.0, abilityname='mortarsynth_upgrade')  # TODO: REWORK THIS
    attackspeedboost = -1
    enemyorigin_abi = None


class MortarSynthInfo(UnitInfo):
    name = 'unit_mortar_synth'
    cls_name = 'unit_mortar_synth'
    displayname = '#CombMortarSynth_Name'
    description = '#CombMortarSynth_Description'
    image_name = 'vgui/combine/units/unit_mortar_synth'
    modelname = 'models/MortarSynth.mdl'
    health = 120
    buildtime = 35.0
    costs = [[('requisition', 60), ('power', 90)], [('kills', 6)]]
    attributes = ['synth', 'mechanic']
    hulltype = 'HULL_MEDIUM_TALL'
    turnspeed = 200
    viewdistance = 768
    sensedistance = 1792
    techrequirements = ['build_comb_tech_center']
    population = 3
    scalebounds = 0.70
    grenades = 1
    sound_select = 'unit_scanner_select'
    sound_move = 'unit_scanner_move'
    abilities = {
        0: 'mortarattack',
        8: 'attackmove',
        9: 'holdposition',
        10: 'patrol',
    }

    class AttackRange(UnitInfo.AttackRange):
        cone = 0.7
        damage = 300.0
        attackspeed = 7.0
        minrange = 128.0
        maxrange = 1792.0
        radiusdamage = 192

    attacks = ['AttackRange']


class OverrunMortarSynthInfo(MortarSynthInfo):
    name = 'overrun_unit_mortar_synth'
    techrequirements = ['or_tier3_research']
    buildtime = 0
    costs = [('kills', 60)]
    abilities = {
        0: 'overrun_mortarattack',
        8: 'attackmove',
        9: 'holdposition',
        10: 'patrol',
    }


class MortarSynthSpeedUpgrade(AbilityUpgradeValue):
    name = 'mortarsynth_upgrade'
    displayname = '#MortarSynthSpeedUpgrade_Name'
    description = '#MortarSynthSpeedUpgrade_Description'
    buildtime = 60.0
    upgradevalue = 144
    costs = [[('requisition', 25), ('power', 25)], [('kills', 20)]]
    techrequirements = []
    image_name = 'vgui/combine/abilities/mortarsynth_upgrade'

    def OnUpgraded(self):
        super().OnUpgraded()
        for unittype in ('unit_mortar_synth', 'overrun_unit_mortar_synth'):
            for unit in list(unitlistpertype[self.ownernumber][unittype]):
                unit.UpdateLocomotionSettings()
