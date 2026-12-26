#!/bin/sh
# EmulationStation runs this when a game is picked: game-start <rom> <name> ...  See /userdata/system/scripts/controls-card.sh
/userdata/system/scripts/controls-card.sh pick "$1"
