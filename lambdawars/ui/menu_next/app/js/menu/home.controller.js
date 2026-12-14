'use strict';

import menuModule from './module';
import { teamSetupLabel } from '../core/format';

var LOBBY_LIST_INTERVAL = 10000;
// Lobbies listed under the quick join
var OTHER_LOBBIES = 4;
// The tutorial message stays until the game loads it, or this long if it doesn't
var TUTORIAL_LOADING_MS = 8000;
var LOBBY_TYPE_LABELS = {
    'public': 'GL_Public',
    'friendsonly': 'GL_FriendsOnly',
    'private': 'GL_Private',
    'offline': 'GL_OfflineGame',
};

// "Annihilation 2v2", "Overrun": the mode with the team setup, without a separator
function modeTitle(modename, mode, teamsetup) {
    return modename + (teamsetup && mode !== 'overrun' ? ' ' + teamSetupLabel(teamsetup) : '');
}

class HomeController {
	/*@ngInject*/
    constructor($scope, $location, $timeout, gamelobbylist, gamelobbymanager, missions, recent) {
		$scope.pageID = 'page';

        // Lobbies: the fullest open one is the quick join, the next ones are listed below it
        $scope.loaded = false;
        $scope.lobbies = [];
        $scope.best = null;
        $scope.others = [];

        function describe(lobby) {
            var item = gamelobbylist.describe(lobby);
            item.modeTitle = modeTitle(item.modename, item.mode, lobby.teamsetup);
            item.slots = [];
            for( var i = 0; i < item.total; i++ ) {
                item.slots.push(i < item.taken);
            }
            return item;
        }

        function onLobbiesUpdated() {
            $scope.$applyAsync(function() {
                $scope.loaded = true;
                $scope.lobbies = gamelobbylist.lobbies.map(describe);
                var waiting = gamelobbylist.waitingForPlayers($scope.lobbies);
                $scope.best = waiting[0] || null;
                $scope.others = waiting.slice(1, 1 + OTHER_LOBBIES);
            });
        }
        gamelobbylist.startUpdating(onLobbiesUpdated, LOBBY_LIST_INTERVAL);
        $scope.$on('$destroy', function() {
            gamelobbylist.stopUpdating(onLobbiesUpdated);
        });

        $scope.joinlobby = function(steamid) {
            gamelobbymanager.joinLobby(steamid);
        };

        // Single player: continue the last played mission, or the first mission with an image
        var lastMission = recent.lastMission();
        $scope.lastMission = lastMission;
        $scope.mission = {};
        if( lastMission ) {
            $scope.lastMissionDifficulty = missions.difficultyLabel(lastMission.difficulty);
        }

        missions.update(function() {
            $scope.$applyAsync(function() {
                var list = (missions.missions || []).map(missions.describe);
                var mission = list.filter(function(m) { return lastMission && m.mapname === lastMission.mapname; })[0] ||
                    list.filter(function(m) { return m.image; })[0] || list[0];
                $scope.missionList = list;
                $scope.mission = mission || {};
            });
        });

        // Opens the mission select with this mission selected
        $scope.openMission = function() {
            var index = ($scope.missionList || []).indexOf($scope.mission);
            missions.missions_index = index >= 0 ? index : 0;
            $location.path('/Missions');
        };

        $scope.tutorialLoading = false;
        $scope.playtutorial = function() {
            if( $scope.tutorialLoading ) {
                return;
            }
            $scope.tutorialLoading = true;
            gameui.creategametutorial();
            $timeout(function() { $scope.tutorialLoading = false; }, TUTORIAL_LOADING_MS);
        };

        // Host again with the settings of the last hosted game
        var lastGame = recent.lastGame();
        $scope.lastGame = lastGame;
        if( lastGame ) {
            $scope.lastGameTitle = modeTitle(lastGame.modename, lastGame.mode, lastGame.teamsetup);
            $scope.lastGameType = LOBBY_TYPE_LABELS[lastGame.lobbytype] || 'GL_Public';
            $scope.hostAgainUrl = '#!/Gamelobby?preset=last' + (lastGame.lobbytype ? '&lobbytype=' + encodeURIComponent(lastGame.lobbytype) : '');
        }

        // The large map: the lobby to join, or the last game when nobody is waiting
        $scope.heroMap = function() {
            if( $scope.best ) {
                return $scope.best.overviewsrc;
            }
            return lastGame ? lastGame.overviewsrc : '';
        };
    }

}

menuModule.controller('HomeController', HomeController);
