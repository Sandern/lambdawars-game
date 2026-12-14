"""Registration and lifecycle helpers for strategic AI CPU players."""
import re
from gameinterface import concommand, FCVAR_CHEAT
from gamemgr import dblist, BaseInfo, BaseInfoMetaclass
from fields import LocalizedStringField
from core.dispatch import receiver
from core.signals import postlevelshutdown, playerdefeated, saverestore_save, saverestore_restore

# Strategic AI db of different types (for custom implementations)
dbid = 'strategicai'
dbstrategicai = dblist[dbid]

# Map of AI players
strategicplayers = {}

@receiver(postlevelshutdown)
def LevelShutdown(sender, **kwargs):
    """Shut down all active strategic AI instances when the map ends."""
    ShutdownAllStrategicAI()

@receiver(playerdefeated)
def OnPlayerDefeated(sender, ownernumber, **kwargs):
    """Shut down the strategic AI when its player is defeated.

    Args:
        sender: Signal sender.
        ownernumber (int): Owner number of the defeated player.
    """
    DisableStrategicAI(ownernumber)
    
# Creation
def CreateAIForFaction(owner, cputype='cpu_wars_default', difficulty=None):
    ''' Creates a new cpu player. 
    
        Args:
            owner (int): Player slot for which to create the cpu player.
            
        Kwargs:
            cputype (str): type of cpu player to create. Can be used by game packages
                           to load another custom player.
            difficulty (object): string identifying the difficulty level of the cpu player.
    '''
    if owner in strategicplayers:
        strategicplayers[owner].Shutdown()
        del strategicplayers[owner]
        
    info = dbstrategicai.get(cputype, None)
    if info == None:
        PrintWarning('Missing cpu for type %s\n' % (cputype))
        return None

    sai = info(owner, difficulty=difficulty)
    strategicplayers[sai.ownernumber] = sai
    sai.Initialize()
    return sai
    
def ShutdownAllStrategicAI():
    """Shut down every registered strategic AI player (CPU player) and clear the mapped players dictionary."""
    for sai in strategicplayers.values():
        sai.Shutdown()
    strategicplayers.clear()
        
class StrategicAIInfoMetaClass(BaseInfoMetaclass):
    """Metaclass that lowercases difficulty keys and exposes helpers on info classes."""
    def __new__(cls, name, bases, dct):
        # Make sure difficulty keys are lower cased
        if 'supporteddifficulties' in dct:
            supporteddifficulties = {}
            for k, v in dct['supporteddifficulties'].items():
                k = k.lower()
                supporteddifficulties[k] = v
            dct['supporteddifficulties'] = supporteddifficulties
    
        newcls = BaseInfoMetaclass.__new__(cls, name, bases, dct)

        for k, v in newcls.supporteddifficulties.items():
            setattr(newcls, 'difficulty_%s' % (k), v)
        
        return newcls
        
class StrategicAIInfo(BaseInfo, metaclass=StrategicAIInfoMetaClass):
    """Info class describing a strategic AI implementation.
    
    Holds display name and supported difficulty levels, and exposes helpers
    to validate and shut down AI instances associated with this info type.
    """
    id = dbid
    displayname = LocalizedStringField(value='')
    
    supporteddifficulties = {
        'easy' : 0,
        'medium' : 2,
        'hard' : 4,
    }

    @classmethod
    def IsValidAI(cls, sai):
        """Return True if the given strategic AI instance is still registered."""
        return sai.ownernumber in strategicplayers
    
    @classmethod
    def ShutdownAI(cls, sai):
        """Shut down and unregister the given strategic AI instance if present."""
        ownernumber = sai.ownernumber
        if ownernumber in strategicplayers:
            strategicplayers[ownernumber].Shutdown()
            del strategicplayers[ownernumber]
            return True
        return False
        
    @classmethod 
    def OnUnLoaded(info):
        """Called when this info type is unloaded; shuts down all AI instances."""
        super().OnUnLoaded()
        
        ShutdownAllStrategicAI()
        
    def OnRestore(self):
        ''' Called after restoring the cpu player from a save file. '''
        pass
        
def EnableStrategicAI(owner, cputype='cpu_wars_default', difficulty=None):
    """Convenience wrapper that creates and initializes a strategic AI player."""
    return CreateAIForFaction(owner, cputype=cputype, difficulty=difficulty)
    
def DisableStrategicAI(owner):
    """Shut down the strategic AI for the given owner if it exists.

    Args:
        owner (int): Owner number whose AI should be disabled.
    """
    ownernumber = int(owner)
    if ownernumber in strategicplayers:
        strategicplayers[ownernumber].Shutdown()
        del strategicplayers[ownernumber]
        return True
    return False
    
# Save/restore of cpu players
@receiver(saverestore_save)
def SaveActiveCPUPlayers(fields, *args, **kwargs):
    """Serialize active strategic AI players into the save/restore fields."""
    for owner, sai in strategicplayers.items():
        fields['saicpuplayer_%d_%s' % (owner, sai.difficulty)] = str(sai.name)
        #print('Saving cpu player %s=%s' % (('saicpuplayer_%d_%d' % (owner, sai.difficulty)), str(sai.name)))
        
@receiver(saverestore_restore)
def RestoreActiveCPUPlayers(fields, *args, **kwargs):
    """Recreate strategic AI players from saved state and call ``OnRestore``."""
    cpuplayer = re.compile('saicpuplayer_(?P<owner>\d+)_(?P<difficulty>\d+)')
    
    for name, value in fields.items():
        match = cpuplayer.match(name)
        if not match:
            continue
        
        sai = EnableStrategicAI(int(match.group('owner')), cputype=value, difficulty=int(match.group('difficulty')))
        if sai:
            sai.OnRestore()
    
@concommand('wars_strategicai_enable', flags=FCVAR_CHEAT)
def CCEnableStrategicAI(args):
    """Console command wrapper to enable strategic AI for an owner slot."""
    CreateAIForFaction(int(args[1]))

@concommand('wars_strategicai_disable', flags=FCVAR_CHEAT)
def CCDisableStrategicAI(args):
    """Console command wrapper to disable strategic AI for an owner slot."""
    ownernumber = int(args[1])
    if not DisableStrategicAI(ownernumber):
        print('No strategic AI for %d' % (ownernumber))
        
@concommand('wars_strategicai_debugprint', flags=FCVAR_CHEAT)
def DebugPrintStrategicAI(args):
    """Print debug info for one or all active strategic AI instances."""
    if args.ArgC() > 1:
        owners = [int(args[1])]
        if owners[0] not in strategicplayers:
            print('No strategic AI for %d' % (owners[0]))
            return
    else:
        owners = strategicplayers.keys()
        
    for owner in owners:
        strategicplayers[owner].PrintDebug()
        