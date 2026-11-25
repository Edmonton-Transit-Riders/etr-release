# Bring it to your city: installing a tracker at a venue

> DRAFT 2026-11-21, not published. Items marked TODO(Mike) need an answer before this goes out.

This guide takes a built tracker from your bench to a wall in a cafe, library or office, and covers what to do when it misbehaves later. You will be able to flash and configure it before you go, get it onto the venue's Wi-Fi on the day, leave the venue with nothing to look after, and recover it remotely without a site visit in most cases.

## Before the venue: flash and configure at home

Do everything you can on your own bench. At the venue you should only be connecting Wi-Fi.

### Flash the firmware

You need Chrome or Edge on a computer (the configurator uses Web Serial, which Firefox and Safari do not have) and a USB-C data cable.

1. Plug the Matrix Portal into the computer.
2. Open the configurator and press **Initial setup**. TODO(Mike): link the configurator other cities should use (ETR's for Join, their own for Fork).
3. Put the board into flashing mode: hold **Boot**, press **Reset** while still holding Boot, then let go of both. The panels go dark when it worked.
4. Press **Flash firmware** and pick the device called "USB JTAG/serial debug unit". If it is not listed, repeat step 3.
5. When the flash finishes, press **Reset** on the board (or unplug and replug it) and continue to Wi-Fi setup.

Notes:

- Make sure the build matches the panels ([hardware.md](hardware.md)). The public setup page offers the released 2x1 build.
- The browser sometimes crashes at the moment a flash completes, because the board's USB port disappears while the page still holds it open. The flash itself is usually fine. Reopen the configurator and carry on from Wi-Fi setup.
- **Check the update channel after any flash.** A flash starts the tracker on Stable. If the tracker is meant to be on Beta or Alpha, set it again and confirm it on the tracker's own web page once it is online. ETR has had trackers that were "set to Alpha" come up on Stable and install the stable build on their first update check. TODO(Mike): say whether the public configurator now sets the channel right after a flash, as the development one does.

### Configure routes

1. Connect it to **your own** Wi-Fi for now (2.4 GHz only, the ESP32 cannot see 5 GHz networks).
2. Continue to configuration. Pick the transit-data server for your city under Advanced ([adopt.md](adopt.md)), then your stops and routes, and how they are shown.
3. Press **Save configuration to device.** The save ends by writing the settings to flash. Without that step they are lost at the next restart.

Settings live in the tracker's flash and survive firmware updates and power cuts.

### Test it like a venue will

- Power-cycle it **at the wall**. It must come back by itself, rejoin Wi-Fi, and show the same routes.
- Note its **device ID** (12 hex characters, shown by the fleet dashboard if you run one, see [fleet.md](fleet.md)) and label the back of the frame with it. TODO(Mike): where else can an installer read the device ID (the tracker's web page, the configurator)?
- Optional: add a **backup Wi-Fi network** (from etr.6). If the main network is unreachable for 2 minutes the tracker tries the backup, and keeps alternating until one connects. A restart always starts on the main network. A phone hotspot works as the backup.

## At the venue: Wi-Fi

What a tracker needs from the venue: a power outlet, and a 2.4 GHz Wi-Fi network that reaches the internet. That is all.

### Ask the venue first

- Network name and password. Do not write passwords into install documents you carry around, and do not put them in tickets or chat.
- Is it 2.4 GHz, or one name for both bands? (Both is fine.)
- Is it a guest network? Guest networks are fine **if they reach the internet**. Many isolate devices from each other, which only matters for remote recovery (below).
- Is there a sign-in page (captive portal)? Trackers cannot click through one. Ask the venue's IT to allow the tracker by its MAC address instead.
- Is it a username-and-password network like eduroam (WPA2-Enterprise)? The tracker cannot be provisioned onto those. Ask for the organization's device or IoT network.

Preference order if you have a choice: the venue's own password network, then a guest network that reaches the internet, then a captive-portal network with the tracker allow-listed, then a small travel router that handles the sign-in for it, then cellular.

Networks that block internet time servers are handled: the tracker falls back to reading the time over HTTPS.

### Option A: from a laptop over USB

Bring the laptop, open the configurator, connect over USB and use its Wi-Fi step to pick the venue's network. This is the most reliable route because you see errors as they happen.

### Option B: from your phone, using the tracker's own hotspot

1. Power the tracker. If it cannot find a network it knows, after a minute or two it starts its own Wi-Fi network named `transit-tracker-` followed by six characters.
2. Join that network from your phone. Its password is set in the firmware (`wifi: ap: password` in `transit-tracker.yaml`). TODO(Mike): decide how installers get this password, and whether a fork should change it.
3. A sign-in page should open by itself. If not, browse to `http://192.168.4.1`.
4. Pick the venue's network, enter its password, save.
5. The tracker restarts and joins. **Its hotspot disappearing is the success signal.**

The hotspot page stores **one** network and replaces whatever was saved before, including a backup network chosen as the main one. Also note that setting Wi-Fi this way does not set the update channel; check it afterwards (see above).

### Phone hotspots as a stand-in

Useful for testing, or as a backup network:

- On an iPhone, turn on **Maximize Compatibility**, or the hotspot is 5 GHz only.
- Watch for a **curly apostrophe** in phone hotspot names (for example "Sam's iPhone" usually uses ’, not '). Typing the straight one gives "No networks found".

## What the venue never has to touch

Tell the venue this, plainly:

- There are no buttons to press, no app, and no account.
- It checks for firmware updates by itself every few hours and installs them; nobody at the venue does anything.
- If the power goes out, it comes back on its own with all its settings.
- If it shows an error for more than a few minutes, unplugging it for ten seconds is the only thing you will ever ask them to do. TODO(Mike): confirm that is the ask, and what contact the venue should use.
- It needs nothing else from their network: no ports opened, no fixed address. (A reserved address on their router helps you, so ask, but it is optional.)

## Before you leave

- The tracker is on the venue's network and showing live departures for the right stops.
- It is on the right update channel, and Auto-Update is on unless you have a reason.
- **Power-cycle it at the wall** and watch it come back by itself, still showing your routes. This is your only chance to prove it survives a power cut while you can still touch it.
- Write down the device ID and the venue's network name (not the password) in your fleet records.
- If you run a fleet dashboard, check the tracker shows up there before you walk out.

## Remote recovery ladder

When a tracker misbehaves, climb from the bottom. Every rung above the first needs the tracker to boot and join Wi-Fi. Below that, someone has to go there.

**1. Look before you touch.** A fleet dashboard ([fleet.md](fleet.md)) tells you whether it is connected, how often it restarts, and which firmware it runs. Most "it's broken" reports are the venue's network or a power cut.

**2. Change its update channel remotely** (etr.6 and later). The maintainer can put a small file on the update host that sets a tracker's channel to Stable, Beta or Alpha. The tracker reads it about every 30 minutes and installs that channel's build. It cannot change anything else. Use it to move a tracker off a bad beta, or back onto a known-good release.

**3. Its own web page, through a computer on the venue's network.** Every tracker serves a web page (`http://<tracker-address>/`) where you can read its version, change Auto-Update and Update Channel, and restart it. The configurator's network mode talks to the same page. To reach it from home you need a computer you control on the venue's network (a "jump host") and an SSH tunnel:

```sh
ssh -N -L 8043:<tracker-address>:80 <you>@<jump-host>
```

Then open `http://localhost:8043/` in your browser, or point the configurator's network mode at `http://localhost:8043`. Use **localhost**, not the tracker's address: a secure (https) page is not allowed to talk to a plain-http address on a local network, but localhost is exempt. If you script it with `curl`, a POST needs a body (`curl -X POST -d '' ...`), or the tracker answers `411 Length Required`. This does not work on a guest network that isolates devices from each other.

TODO(Mike): what jump host do you recommend for other orgs (a small always-on computer at the venue, a volunteer's laptop on site, or no jump host at all)? A jump host is also something new at the venue that needs looking after and backing up.

**4. Upload firmware through its web page.** The same page can take a firmware file (the `.ota.bin` from a release). This replaces the program and keeps settings. Only do it when you can get there if it goes wrong: if the new firmware fails to boot or join Wi-Fi, there is no rung left below the network without USB.

**5. USB, on site.** Plug a laptop in and reflash. Save the settings first (`firmware/tools/serial_rpc.py dump before.json`), flash, then restore them (`serial_rpc.py restore before.json`). A full factory image at address 0 resets saved settings. Writing only the program at 0x10000 keeps them, but on a tracker that has updated itself over the air the running program may be in the other slot, so read the partition table first. TODO(Mike): the README says Wi-Fi survives a factory flash and only display settings need restoring, while other notes say a factory flash blanks all settings. Which is right for the current builds?

### Common faults

| What you see | Likely cause | What to do |
|---|---|---|
| "Waiting for time sync" for a long time | No working internet from the venue network | Check the network reaches the internet. Time servers being blocked is handled. |
| "Error loading schedule" | The tracker cannot reach the transit-data server | Check the server, then the venue network. |
| Will not join a home router it used to join, "Auth Expired" | Some home gateways lock out a device after repeated failed joins, and a tracker that keeps retrying keeps the lock going | Unplug the tracker for a while, then plug it back in. |
| Joins Wi-Fi but no data, only right after a restart, on one particular network | Some networks are slow to pass traffic for freshly joined devices | Wait several minutes before concluding anything. ETR measured this on a home gateway with every firmware, including upstream's. |
| Coloured badges look wrong | Panel pinning | See [hardware.md](hardware.md). |
| Flicker | Power first, then refresh rate | See [hardware.md](hardware.md). |

## Do not

- **Do not push firmware remotely to a tracker you cannot reach by USB** unless you accept a site visit if it fails.
- **Do not turn on Auto-Update on a tracker running stock upstream firmware with a multi-panel layout.** It follows upstream's update address and would install upstream's generic single-panel image. Move it to your channel by USB first.
- **Do not add the venue's network to your own private network** (VPN subnet routes and the like). The tunnel above gives you what you need without that.

See also: [adopt.md](adopt.md), [hardware.md](hardware.md), [fleet.md](fleet.md).
