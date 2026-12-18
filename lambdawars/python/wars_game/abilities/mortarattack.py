from core.abilities import AbilityTarget
from fow import FogOfWarMgr

if isserver:
    from core.units import BehaviorGeneric


    # Actions
    class ActionDoShootGrenade(BehaviorGeneric.ActionAbility):
        def OnStart(self):
            return self.SuspendFor(ActionShootGrenade, 'Shooting grenade', self.order)

        def OnResume(self):
            self.order.Remove(dispatchevent=False)
            return super().OnResume()

        def OnEnd(self):
            super().OnEnd()

            if not self.order.ability.stopped:
                self.order.ability.Cancel()


    class ActionShootGrenade(BehaviorGeneric.ActionMoveInRangeAndFace):
        def Init(self, order):
            target = order.position

            super().Init(target, self.outer.unitinfo.AttackRange.maxrange)

            self.order = order
            self.ability = order.ability

        def Update(self):
            if not self.target:
                self.ability.Cancel()
                return self.Done('Lost target')
            return super().Update()

        def OnInRangeAndFacing(self):
            ability = self.ability
            ability.SetNotInterruptible()

            outer = self.outer
            outer.enemyorigin_abi = self.target
            outer.DoAnimation(outer.ANIM_RANGE_ATTACK1)
            self.ability.Completed()
            self.order.Remove(dispatchevent=True)
            return self.SuspendFor(self.behavior.ActionWaitForActivity, 'Executing attack', outer.animstate.specificmainactivity)


class AbilityMortarAttack(AbilityTarget):
    # Info
    name = "mortarattack"
    displayname = '#MortarSynthAttack_Name'
    description = '#MortarSynthAttack_Description'
    image_name = 'VGUI/combine/abilities/mortar_synth_attack_icon.vmt'
    costs = []
    rechargetime = 7
    supportsautocast = False
    defaultautocast = False
    minrange = 256
    # Ability
    if isserver:

        def DoAbility(self):
            data = self.mousedata
            if FogOfWarMgr().PointInFOW(data.endpos, self.ownernumber):
                self.Cancel(cancelmsg='#Ability_NoVision', debugmsg='Player has no vision at target point')
                return
            startpos = self.unit.GetAbsOrigin()
            dist = startpos.DistTo(data.endpos)
            if not dist > self.minrange:
                self.Cancel(cancelmsg='#Ability_TooCloseRange')
                return

            self.unit.AbilityOrder(ability=self, target=data.ent, position=data.endpos)

        behaviorgeneric_action = ActionDoShootGrenade

    @classmethod
    def GetRequirements(info, player, unit):
        requirements = super().GetRequirements(player, unit)
        if unit.enemyorigin_abi:
            requirements.add('alreadyfired')
        return requirements


class OverrunAbilityMortarAttack(AbilityMortarAttack):
    # Info
    name = "overrun_mortarattack"
    supportsautocast = True
    defaultautocast = True
