from srcbase import *
from vmath import *
from core.units import UnitDamageControllerInfo, CreateUnit
from wars_game.attributes import ExplosiveAttribute
from entities import entity, CBaseGrenade as BaseClass

if isserver:
    from entities import CTakeDamageInfo, EFL_FORCE_CHECK_TRANSMIT, Class_T, RadiusDamage
    from utils import UTIL_SetSize, UTIL_Remove, ExplosionCreate
else:
    from entities import (
        C_SpriteTrail, DATA_UPDATE_CREATED, CLIENT_THINK_ALWAYS,
        SHOULDTRANSMIT_START, SHOULDTRANSMIT_END,
    )
    from playermgr import GetOwnerTeamColor


class UnitDamageControllerMortarSynthInfo(UnitDamageControllerInfo):
    name = 'unit_damage_controller'
    attributes = ['explosive']


@entity('grenade_energy', networked=True)
class GrenadeEnergy(BaseClass):
    if isserver:
        def Precache(self):
            self.PrecacheModel("models/Weapons/w_Grenade.mdl")
            self.PrecacheModel("sprites/bluelaser1.vmt")

            self.PrecacheScriptSound("BaseGrenade.Explode")
            self.PrecacheScriptSound("BaseExplosionEffect.Sound")

        def Spawn(self):
            self.Precache()
            self.SetSolid(SOLID_BBOX)
            self.SetMoveType(MOVETYPE_FLYGRAVITY)
            self.SetSolidFlags(FSOLID_NOT_STANDABLE)

            self.SetModel("models/Weapons/w_Grenade.mdl")
            UTIL_SetSize(self, vec3_origin, vec3_origin)

            self.SetTouch(self.GrenadeSpitTouch)
            self.SetNextThink(gpGlobals.curtime + 0.1)

            self.damage = self.ANTLIONWORKER_SPITGRENADEDMG
            self.damageradius = self.ANTLIONWORKER_SPITGRENADERADIUS
            self.damagetype = DMG_BLAST
            self.takedamage = DAMAGE_NO
            self.health = 1

            self.SetCollisionGroup(self.CalculateIgnoreOwnerCollisionGroup())
            self.AddEFlags(EFL_FORCE_CHECK_TRANSMIT)

        def UpdateOnRemove(self):
            if self.damagecontroller:
                self.damagecontroller.Remove()

            super().UpdateOnRemove()

        def Event_Killed(self, info):
            self.Detonate()

        def GrenadeSpitTouch(self, pOther):
            if pOther.IsSolidFlagSet(FSOLID_VOLUME_CONTENTS | FSOLID_TRIGGER):
                if pOther.takedamage == DAMAGE_NO or pOther.takedamage == DAMAGE_EVENTS_ONLY:
                    return

            if pOther.GetCollisionGroup() == COLLISION_GROUP_PROJECTILE:
                return

            self.Detonate()

        def Detonate(self):
            origin = self.GetAbsOrigin()
            self.takedamage = DAMAGE_NO
            self.damagecontroller = CreateUnit('unit_damage_controller', owner_number=self.GetOwnerNumber())
            if not self.GetThrower():
                self.SetThrower(self.damagecontroller)

            ExplosionCreate(origin, self.GetAbsAngles(), self, 0, 150, True)
            info = CTakeDamageInfo(self, self.GetThrower(), self.damage, self.damagetype)
            info.attributes = {ExplosiveAttribute.name: ExplosiveAttribute(self.GetThrower())}
            RadiusDamage(info, origin, self.damageradius, Class_T.CLASS_NONE, self.GetOwnerEntity())

            UTIL_Remove(self)

        damagecontroller = None
        # Settings
        ANTLIONWORKER_SPITGRENADEDMG = 500
        ANTLIONWORKER_SPITGRENADERADIUS = 150
    else:
        glow_trail = None

        def OnDataChanged(self, updateType):
            super().OnDataChanged(updateType)
            if updateType == DATA_UPDATE_CREATED:
                self.CreateTrail()
            elif self.glow_trail:
                self.UpdateTrailColor()

        def NotifyShouldTransmit(self, state):
            super().NotifyShouldTransmit(state)
            if state == SHOULDTRANSMIT_END:
                self.DestroyTrail()
            elif state == SHOULDTRANSMIT_START:
                self.CreateTrail()

        def UpdateOnRemove(self):
            self.DestroyTrail()
            super().UpdateOnRemove()

        def CreateTrail(self):
            if self.glow_trail:
                return

            trail = C_SpriteTrail()
            if not trail.InitializeAsClientEntity("sprites/bluelaser1.vmt", False):
                return

            trail.SetAbsOrigin(self.GetAbsOrigin())
            attachment = self.LookupAttachment("fuse")
            if attachment > 0:
                trail.SetAttachment(self, attachment)
            else:
                trail.FollowEntity(self)
            color = GetOwnerTeamColor(self.GetOwnerNumber())
            trail.SetTransparency(kRenderTransAdd, color.r(), color.g(), color.b(), 255, kRenderFxNone)
            trail.SetStartWidth(16.0)
            trail.SetEndWidth(1.0)
            trail.SetLifeTime(0.6)
            trail.AddEffects(EF_NOSHADOW | EF_NORECEIVESHADOW)
            trail.TurnOn()
            trail.UpdateVisibility()
            trail.SetNextClientThink(CLIENT_THINK_ALWAYS)
            self.glow_trail = trail.GetHandle()

        def UpdateTrailColor(self):
            if not self.glow_trail:
                return

            color = GetOwnerTeamColor(self.GetOwnerNumber())
            self.glow_trail.SetColor(color.r(), color.g(), color.b())

        def DestroyTrail(self):
            if self.glow_trail:
                self.glow_trail.Remove()
                self.glow_trail = None
