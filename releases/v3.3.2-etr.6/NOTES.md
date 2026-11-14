A second departure time, a backup Wi-Fi network, and steadier connections.

New
- Show the departure after next: with "only the next departure for each route",
  a row can show two times, like "5m, 12m". Off by default; turn it on in the
  configurator.
- Backup Wi-Fi: give the tracker a second network (a phone hotspot works). If
  its main network is unreachable for 2 minutes it tries the backup, and keeps
  alternating until one connects. A restart always starts on the main network.
- ETR can move a tracker between update channels remotely, when its owner asks.
  Nothing else on the tracker can be changed this way.
- A third update channel, Alpha, for the few trackers ETR uses to try a build
  before beta testers get it. Stable is still the default.

Fixed
- A tracker on a network that is slow to join no longer restarts itself every
  minute or so while it is still joining. It restarts only after 15 failed
  connections made with Wi-Fi up.
- A short Wi-Fi dropout (up to about a minute) no longer ends the connection to
  the feed server.
- Update checks: a failed check is retried after 5 minutes instead of 6 hours,
  only the channel the tracker follows is checked, and changing the channel
  installs that channel's build right away.
- On networks that block internet time servers, the clock is now kept correct
  after a restart too.
- The Wi-Fi password is no longer written to the tracker's log during setup.
- Badge layout on 2x1 signs: the three rows are now evenly spaced. The middle
  and bottom rows sat one pixel too high. The last pixel of a lowercase "j" tail
  is now cut off on the bottom row instead of the top row.

Other
- The tracker tells the feed server its update channel, hardware model and why
  it last restarted, so ETR can spot a tracker that is restarting or on the
  wrong build.
- 2x2 signs: Auto-Detect orientation no longer turns a correctly hung sign over.
