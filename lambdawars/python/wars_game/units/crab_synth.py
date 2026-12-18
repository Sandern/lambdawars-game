from srcbase import *
from math import ceil
from te import CEffectData, DispatchEffect
from vmath import *
from entities import entity, Activity, FireBulletsInfo_t, CreateEntityByName
from fields import SetField
from gamerules import GetAmmoDef
from core.units import UnitInfo, UnitBaseCombat as BaseClass

if isserver:
    from core.units import BaseAction
    from utils import ExplosionCreate
import random


@entity('unit_crab_synth', networked=True)
class UnitCrabSynth(BaseClass):
    def __init__(self):
        super().__init__()

        self.serverdoimpactandtracer = True

    gibmodelnames = [
        'models\Gibs\synth_gib1.mdl',
        'models\Gibs\synth_gib2.mdl',
        'models\Gibs\synth_gib3.mdl',
        'models\Gibs\synth_gib4.mdl',
        'models\Gibs\synth_gib5.mdl',
        'models\Gibs\synth_gib6.mdl',
        'models\Gibs\synth_gib7.mdl',
    ]
    if isserver:
        def Precache(self):
            super().Precache()
            for gibmodelname in self.gibmodelnames:
                self.PrecacheModel(gibmodelname)

            self.PrecacheScriptSound('CrabSynth.Single')

        __firetimeout = 0.25

        def StartRangeAttack(self, enemy):
            if (gpGlobals.curtime - self.nextattacktime) > self.__firetimeout:
                self.nextattacktime = gpGlobals.curtime - 0.001

            while self.nextattacktime < gpGlobals.curtime:
                attackinfo = self.unitinfo.AttackRange
                self.nextattacktime = gpGlobals.curtime + attackinfo.attackspeed - 0.001
                self.FireCannon()
            return False

    def Spawn(self):
        super().Spawn()
        ammodef = GetAmmoDef()
        self.ammotype = ammodef.Index("AR2")
        self.SetBloodColor(DONT_BLEED)

    def FireCannon(self):
        if not self.enemy:
            return

        # Fire directly at the target
        target_pos = self.enemy.BodyTarget(self.GetAbsOrigin())
        vecMuzzle = self.GetAbsOrigin() + Vector(0, 0, 100)
        vecToEnemy = target_pos - vecMuzzle
        VectorNormalize(vecToEnemy)
        info = FireBulletsInfo_t()
        info.ammotype = self.ammotype
        info.shots = 1
        info.vecsrc = vecMuzzle
        info.vecdirshooting = vecToEnemy
        info.vecspread = vec3_origin
        info.distance = self.unitinfo.AttackRange.maxrange + 128
        info.tracerfreq = 1
        info.damage = self.unitinfo.AttackRange.damage

        self.FireBullets(info)
        self.DoMuzzleFlash()

        self.EmitSound('CrabSynth.Single')

    def DoMuzzleFlash(self):
        super().DoMuzzleFlash()

        data = CEffectData()
        data.attachmentindex = self.LookupAttachment("muzzle")
        data.entindex = self.entindex()
        DispatchEffect("AR2Impact", data)

    def GetTracerType(self):
        return "AR2Tracer"

    acttables = {
        Activity.ACT_RUN: Activity.ACT_WALK,
    }

    def PreDetonate(self):
        self.SetThink(self.Explode)
        self.SetNextThink(gpGlobals.curtime + 0.1)

    def Explode(self):
        self.takedamage = DAMAGE_NO
        ExplosionCreate(self.WorldSpaceCenter(), self.GetLocalAngles(), self, 1, 128, True)

        # Remove myself a frame from now to avoid doing it in the middle of running AI
        self.SetThink(self.SUB_Remove)
        self.SetNextThink(gpGlobals.curtime)

        nGib = random.randint(3, len(self.gibmodelnames))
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

    if isserver:
        class BehaviorGenericClass(BaseClass.BehaviorGenericClass):
            class ActionDie(BaseAction):
                def OnStart(self):
                    self.outer.PreDetonate()

    regenerationtime = 0

    def UnitThink(self):
        super().UnitThink()
        if self.health < self.maxhealth and self.unitinfo.regeneration:
            self.Regeneration()

    def Regeneration(self):
        if self.regenerationtime < gpGlobals.curtime:
            regenerationamount = self.unitinfo.regenerationamount
            if self.energy < regenerationamount:
                return
            self.regenerationtime = self.unitinfo.regenerationtime + gpGlobals.curtime
            self.health = min(self.health + regenerationamount, self.maxhealth)
            self.TakeEnergy(regenerationamount)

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


class CrabSynthInfo(UnitInfo):
    name = 'unit_crab_synth'
    cls_name = 'unit_crab_synth'
    displayname = '#CombCrabSynth_Name'
    description = '#CombCrabSynth_Description'
    image_name = 'vgui/combine/units/unit_crab_synth'
    modelname = 'models/synth_crab.mdl'
    hulltype = 'HULL_LARGE'
    scale = 0.90
    health = 1450
    buildtime = 40.0
    costs = [('requisition', 150), ('power', 150)]
    attributes = ['synth', 'mechanic']
    maxspeed = 120
    turnspeed = 50
    viewdistance = 896
    sensedistance = 1024
    techrequirements = ['build_comb_tech_center']
    population = 5
    regeneration = True
    regenerationamount = 20
    regenerationtime = 1.0
    unitenergy = 200
    unitenergy_initial = -1
    sound_select = 'unit_crab_synth_select'
    sound_move = 'unit_crab_synth_move'
    sound_attack = 'unit_crab_synth_attack'
    infest_zombietype = None
    abilities = {
        8: 'attackmove',
        9: 'holdposition',
        10: 'patrol',
    }

    class AttackRange(UnitInfo.AttackRange):
        cone = 0.7
        damage = 20.0
        attackspeed = 0.1
        maxrange = 768.0

    attacks = ['AttackRange']
    sai_hint = set(['sai_unit_combat'])


class OverrunCrabSynthInfo(CrabSynthInfo):
    name = 'overrun_unit_crab_synth'
    costs = [('kills', 40)]
    techrequirements = ['or_tier3_research']
    buildtime = 0
