from core.abilities import AbilityBase
from particles import *


class AbilityRevolutionaryFervor(AbilityBase):
    name = 'revolutionaryfervor'
    displayname = "#RebRevFervor_Name"
    description = "#RebRevFervor_Description"
    image_name = 'vgui/rebels/abilities/revolutionaryfervor'
    hidden = True  # Hidden from abilitypanel
    accuracybonus = 0.1

    @classmethod
    def SetupOnUnit(info, unit):
        super().SetupOnUnit(unit)

        if not hasattr(unit, 'revolutionaryfervornextcheck'):
            unit.revolutionaryfervoractive = False
            unit.revolutionaryfervornextcheck = gpGlobals.curtime + 0.5

    @classmethod
    def OnUnitThink(info, unit):
        if unit.revolutionaryfervornextcheck > gpGlobals.curtime:
            return

        unit.revolutionaryfervornextcheck = gpGlobals.curtime + 0.5
        count = 0
        for other in unit.senses.GetOthers():
            if other and 'revolutionaryfervor' in other.unitinfo.abilities.values():
                count += 1
                if count >= 4:
                    break
        if count < 4:
            if unit.revolutionaryfervoractive:
                unit.accuracy -= info.accuracybonus
                unit.overrideaccuracy = unit.accuracy  # Let client know
                unit.revolutionaryfervoractive = False
            return

        if not unit.revolutionaryfervoractive:
            unit.accuracy += info.accuracybonus
            unit.overrideaccuracy = unit.accuracy  # Let client know
            unit.revolutionaryfervoractive = True
