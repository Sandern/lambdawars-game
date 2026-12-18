from srcbase import SURF_SKY, DMG_SHOCK, FL_NPC
from vmath import Vector
from gameinterface import CPVSFilter
from utils import UTIL_ImpactTrace, UTIL_Tracer, TRACER_DONT_USE_ATTACHMENT
from entities import entity, Activity, WeaponSound, FireBulletsInfo_t
from core.weapons import VECTOR_CONE_1DEGREES, WarsWeaponBase
from te import te
from wars_game.statuseffects import StunnedEffectInfo
from wars_game.attributes import TauCannonAltAttribute

if isserver:
    from entities import CTakeDamageInfo, RadiusDamage, CLASS_NONE
    from utils import UTIL_EntitiesInBox


@entity('weapon_tau', networked=True)
class WeaponTau(WarsWeaponBase):
    def __init__(self):
        super().__init__()

        self.bulletspread = VECTOR_CONE_1DEGREES

    def DoImpactEffect(self, tr, damagetype):
        # Draw our beam
        self.DrawBeam(tr.startpos, tr.endpos)

        if (tr.surface.flags & SURF_SKY) == False:
            filter = CPVSFilter(tr.endpos)
            te.GaussExplosion(filter, 0.0, tr.endpos, tr.plane.normal, 0)

            UTIL_ImpactTrace(tr, self.primaryammotype)

    def DrawBeam(self, startPos, endPos):
        if isclient:
            # Tracer down the middle
            UTIL_Tracer(startPos, endPos, 0, TRACER_DONT_USE_ATTACHMENT, 6500, False, "GaussTracer")

    def PrimaryAttack(self):
        owner = self.GetOwner()

        self.SendWeaponAnim(self.GetPrimaryAttackActivity())

        vecShootOrigin, vecShootDir = self.GetShootOriginAndDirection()

        # NOTE: Do not use nextprimaryattack for attack time sound, otherwise it fades out too much.
        self.WeaponSound(WeaponSound.SINGLE, gpGlobals.curtime)
        self.nextprimaryattack = gpGlobals.curtime + self.firerate

        info = FireBulletsInfo_t()
        info.shots = 1
        info.vecsrc = vecShootOrigin
        info.vecdirshooting = vecShootDir
        info.vecspread = self.bulletspread
        info.distance = self.maxbulletrange
        info.ammotype = self.primaryammotype
        info.tracerfreq = 0
        info.damage = float(self.AttackPrimary.damage) / info.shots
        info.attributes = self.primaryattackattributes

        owner.FireBullets(info)

    def SecondaryAttack(self, origin, dmg, radius, duration=1.1, target=None):
        self.nextprimaryattack = self.nextsecondaryattack = gpGlobals.curtime + duration
        self.WeaponSound(WeaponSound.WPN_DOUBLE, gpGlobals.curtime)
        self.SendWeaponAnim(Activity.ACT_VM_FIDGET)
        self.dmg = dmg
        self.origin = origin
        self.radius = radius
        self.target = target
        self.SetThink(self.DelayedAttack, self.nextprimaryattack, "DelayedFire")

    origin = None
    dmg = 0
    radius = 0
    target = None

    def DelayedAttack(self):
        dmg = self.dmg
        radius = self.radius
        target = self.target
        if target:
            origin = self.target.GetAbsOrigin()
        else:
            origin = self.origin
        owner = self.GetOwner()
        if not owner:
            return

        self.SendWeaponAnim(Activity.ACT_VM_SECONDARYATTACK)

        # NOTE: Do not use nextprimaryattack for attack time sound, otherwise it fades out too much.
        self.WeaponSound(WeaponSound.SPECIAL1, gpGlobals.curtime)
        self.nextprimaryattack = self.nextsecondaryattack = gpGlobals.curtime + 1.5

        owner.DoAnimation(owner.ANIM_ALTFIRE)
        self.RadiusDamage(origin, dmg, radius)

    def RadiusDamage(self, origin, dmg, radius):
        owner = self.GetOwner()
        dmg_info = CTakeDamageInfo(self, owner, dmg, DMG_SHOCK)
        dmg_info.attributes = {TauCannonAltAttribute.name: TauCannonAltAttribute(owner)}

        RadiusDamage(dmg_info, origin, radius, CLASS_NONE, None)
        vec_radius = Vector(radius, radius, radius)
        enemies = UTIL_EntitiesInBox(32, origin - vec_radius, origin + vec_radius, FL_NPC)
        for enemy in enemies:
            if not owner.IsValidEnemy(enemy):
                continue
            if not enemy.IsAlive():
                continue
            StunnedEffectInfo.CreateAndApply(enemy, attacker=owner, duration=3)

    clientclassname = 'weapon_tau'
    muzzleoptions = ''

    class AttackPrimary(WarsWeaponBase.AttackRange):
        maxrange = 896.0
        attackspeed = 0.30
        damage = 10
        attributes = ['tau']
