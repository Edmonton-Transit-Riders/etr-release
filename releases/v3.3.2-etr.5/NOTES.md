Shows the correct Alberta time.

- Clock times on the display now use Edmonton time. Before this, the firmware
  used Pacific time, so arrival times shown as a clock time were an hour early.
- Follows Alberta's year-round time (UTC-6): no clock change in November.
- No other changes from v3.3.2-etr.4.

Emergency patch: built directly on v3.3.2-etr.4 with this one change. It skips
the usual bench soak (exception recorded here, as the release rules require).
