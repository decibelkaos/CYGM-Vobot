# CYGM_Vobot

A Vobot Mini Dock app that shows CGM readings from Dexcom Share, LibreLinkUp
or Nightscout: a large value colored by range, delta, trend arrow, a 3/6/12 h
chart, a night face and bedside alerts. It is a fork of
[CYGM](https://github.com/decibelkaos/CYGM), the parent project
([cygm.me](https://cygm.me)).

Set it up on the dock under **Home → Settings → Application Settings**, then
open the dock's address in a browser and fill in the CYGM_Vobot form.

The app sends a heartbeat to `cygm.me` every 15 minutes with a random device
ID and the app version. It sends no glucose data, sign-in details or location.

**Secondary display only.** Keep your official CGM app or receiver and its
alerts on, and confirm on your official CGM system before dosing or treating.

Full documentation: https://github.com/decibelkaos/CYGM-Vobot
