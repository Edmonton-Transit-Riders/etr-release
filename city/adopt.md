# Bring it to your city: Join or Fork

> DRAFT 2026-11-21, not published. Items marked TODO(Mike) need an answer before this goes out.

This page helps a transit-riders group in another city decide how to run Transit Trackers: **Join** Edmonton Transit Riders' (ETR's) firmware and update channel, or **Fork** it and run your own. By the end you will know what each path costs you, which choice is hard to undo, and where your city's transit data can come from.

## The short version

| | Join | Fork |
|---|---|---|
| Firmware | ETR's builds | Your own builds of the same source |
| Updates | Your trackers update when ETR releases | You build, test and release |
| Update address | ETR's, compiled into every tracker | Yours, compiled into every tracker |
| Branding on the status screens | ETR's wordmark and blue | Yours |
| Routes and transit data | Yours, set per tracker | Yours |
| Server work | None | A static web host for firmware, plus everything in this repo |
| Licence obligations | ETR's | Yours, including GPLv3 source (see below) |

Start with Join unless you already know you need your own branding or release schedule. The one thing to get right on day one is the update address, because it cannot be changed in the field without a reflash or a release.

## Join: use ETR's firmware and update channel

You flash ETR's released firmware, then configure your own stops and routes and point the tracker at a transit-data server that covers your city.

What you get:

- No build machine, no hosting, no release process.
- Your trackers follow ETR's update channels (Stable by default, Beta if you opt a tracker in). When ETR promotes a release, your trackers install it on their next check.
- Every release has already run on ETR's bench, alpha and beta trackers before it reaches Stable. See [fleet.md](fleet.md) for those stages.

What you accept:

- **ETR decides when releases happen and what is in them.** A tracker installs whatever its channel's manifest names if it differs from what it runs, newer or older.
- **ETR's branding.** The status screens (startup, "Waiting for time sync", errors) show the ETR wordmark in ETR blue. Route badges show your city's routes, but the configurator's "Use ETR defaults" button loads Edmonton's badge colours, so set yours by hand.
- **Only released hardware models.** Panel geometry is compiled in, so each hardware model is a separate build. Today only the P2.5 2x1 (`p25-2x1`) is on ETR's channel. The P2 128x64 is planned to join in a later release. See [hardware.md](hardware.md).
- **ETR can move your tracker between update channels** (Stable, Beta, Alpha) with a per-tracker file on its update host. That is the only setting it can change this way. ETR only does it when a tracker's owner asks.
- The tracker checks ETR's update host every few hours, so ETR's web server sees each tracker's address when it checks for updates. TODO(Mike): state what ETR logs and keeps from update checks, for other orgs' privacy pages.

TODO(Mike): Is Join actually on offer to other orgs today, and is there anything to sign up for (a contact address, a list of Join orgs, a way to hear about releases)?

## Fork: your own update site, branding and domain

You clone the four repos (firmware, display component, configurator, and the release tooling in `etr-release`), set your own values, build your own releases and host your own update site.

What you get:

- Your own name and colours on the status screens, your own configurator defaults, your own release schedule and beta testers.
- Your own hardware models, if you want panels ETR does not ship.

What it costs:

- A static web host for the update site. ETR's tooling supports Cloudflare Pages (`release.sh deploy`) or a self-hosted directory behind a web server (`release.sh publish`).
- Someone who can build firmware (Docker, git, python3, curl) and run the release stages properly. A bad stable release reaches every tracker you have, including ones nobody is watching.
- Keeping up with ETR's and upstream's fixes yourself.

### What to change

Everything lives in `etr-release/channel.conf`, the one file the README says to edit when the channel moves:

| Setting | What it is |
|---|---|
| `SITE_URL` | Your update site. **Compiled into every firmware build.** Pick it carefully, see the next section. |
| `PUBLISH_DIR` or `PAGES_PROJECT` | Where the site is published: a local directory, or a Cloudflare Pages project. |
| `DEV_SITE_URL`, `DEV_PUBLISH_DIR` | Optional public release log (ETR's is called ttdev). Not compiled in, can change any time. |
| `CONTACT_EMAIL`, `GITHUB_ORG` | Shown on the release log for problem reports and source links. |
| `PUBLIC_API_HOST` | The transit-data server your configurator suggests by default. |
| `ETR_DEFAULTS_FILE` | Default route badge codes and colours for your city. |
| `FIRMWARE_REPO`, `COMPONENT_REPO`, `CONFIGURATOR_REPO` | Where you cloned the source repos. |

Branding lives in the firmware YAML (`transit-tracker.yaml`): `status_image` and `status_color` set the wordmark and colour of the status screens, and the configurator carries its own logo and name. TODO(Mike): list every place a fork has to change ETR's name and logo (firmware images, configurator static files, ttdev, the time fallback URL).

The firmware also has a `time_fallback_url`: on networks that block internet time servers, the tracker reads the clock from that URL's `Date` header. It points at ETR's update host today. A fork should point it at its own host.

Read the "Rules that keep devices safe" section of `etr-release/README.md` before your first release. In particular: never reuse a version number or filename, and never rename a saved setting (the build checks this for you).

### Licensing: GPLv3 source is owed with every binary

The firmware is built from three upstream projects, and each keeps its licence:

- the firmware YAML is Eastside Urbanism's, **CC BY-NC-SA 4.0**;
- the display component and the configurator are TJ Horner's, **MIT**;
- **ESPHome's C++ runtime, compiled into every binary, is GPLv3.**

If you publish firmware binaries (and an update site does exactly that), you must also make the corresponding source available. ETR does this by publishing its forks on GitHub and writing a `SOURCE.txt` beside every release that names the exact commits it was built from. Do the same: push your forks before your first release, keep their history, and never publish a binary whose commits are not public.

The upstream authors gave ETR permission to use the project, including for other Canadian transit advocacy organizations. That permission was given privately, and the public licence still says NonCommercial, which matters if you plan to sell trackers. TODO(Mike): can other orgs rely on ETR's permission, or should each org ask Eastside Urbanism and TJ Horner directly? Is a public statement of the grant planned?

Always credit the upstream projects visibly, and never remove licence files.

## The trap: the update address is compiled in

Every tracker has its update address (`SITE_URL`) baked into its firmware. It checks `<SITE_URL>/firmware/manifest.json` (or the beta or alpha manifest) and nothing else. That has three consequences.

**1. Choose the hostname before the first tracker ships.** Use a domain your organization controls and expects to keep for years, not a volunteer's personal domain. Keep the hostname answering for good.

**2. Moving your own fork to a new domain takes a release.** From ETR's README:

1. Make the new hostname serve the same site as the old one.
2. Change `SITE_URL`, build a release and move it through beta to stable as usual. Trackers fetch it from the OLD address, and from then on poll the new one.
3. Keep the old hostname answering until no tracker is still on an older release. In practice, keep it forever.

**3. Join, then Fork later, is a per-tracker job.** A Join tracker polls ETR's update address. ETR's channels serve every Join tracker at once, so ETR cannot ship "switch to your host" to only your trackers through them. To move a tracker to your fork you reflash it with your build: over USB, or by uploading your `.ota.bin` through the tracker's own web page on its local network (see the recovery ladder in [install.md](install.md)). Until you do, it keeps following ETR. TODO(Mike): would ETR ever help with a handover (for example a separate per-org model path that ETR points at the new host), or is reflashing the only route?

Also note: trackers running **stock upstream** firmware follow upstream's update address, and installing ETR's or your firmware the first time is always a USB flash. Older ETR builds without an update address also join a channel only by USB.

## Transit data for your city

A tracker does not read your transit agency's data directly. It connects to a **transit-data API server** (TJ Horner's open-source `transit-tracker-api`), which reads the agency's GTFS and real-time feeds and sends the tracker a small schedule. The server is set per tracker, under Advanced in the configurator. You have three options.

1. **Upstream's community server.** As of 2026-10-30 it already served these Canadian cities: Toronto (TTC, feed `ttc`), Vancouver (TransLink, `translink`), Winnipeg (`wpt`), Montreal (STM, `stm`), Quebec City (RTC, `rtc`), Ottawa (OC Transpo, `oct`) and Edmonton (`ets`). It is volunteer-run with no uptime promise, and its schedule syncs can lag.
2. **ETR's server.** It covers Edmonton, and Calgary is also live on it. TODO(Mike): which other regions are on ETR's feed server today, and is ETR willing to add a city on request?
3. **Your own server.** The API is open source and runs under Docker Compose. This belongs with the Fork path: worth it when no one else carries your city, or carries it badly.

What we found when we checked upstream's Canadian feeds on 2026-10-30 (a snapshot, check again before you decide):

| City | Static schedule | Real-time on upstream's server | Notes |
|---|---|---|---|
| Ottawa | yes | good (33 of 40 sampled trips live) | |
| Montreal | yes | partial (15 of 60) | agency real-time needs an API key |
| Vancouver | yes | partial (8 of 60) | agency real-time needs a free key |
| Toronto | yes, but the loaded schedule ended 2026-10-31 unless re-synced | none (0 of 60 at rush hour) | the TTC's own real-time feed is open and needs no key |
| Quebec City | yes | none (0 of 50) | |
| Winnipeg | yes | none | the agency has no GTFS real-time feed, only its own API, so schedule-only is expected |
| Calgary | on ETR's server | yes | open data, no key |

**Suggested approach:** start on upstream's server if it carries your city, the same way Calgary started on ETR's. Host your own (or ask ETR) only when your city is missing or its real-time data is broken there. Toronto is the clearest case: open real-time data that upstream's server was not using. Before hosting a big city, measure bandwidth over a peak period: a real-time feed is fetched about four times a minute, and Toronto's was estimated at several GB a day.

TODO(Mike): add the upstream server's address and the configurator steps for switching a tracker to it, once you are happy naming it in a public guide.

## Deciding

- You want trackers up this season with the least work: **Join.**
- You need your own name on the screen, a model ETR does not ship, or your own release timing: **Fork**, and set `SITE_URL` on your own domain before the first tracker goes out.
- You are not sure: **Join** for a handful of trackers you can reach by USB, and decide before you have trackers you cannot reach.

See also: [hardware.md](hardware.md) (what to buy and build), [install.md](install.md) (flashing and venues), [fleet.md](fleet.md) (running many trackers).
