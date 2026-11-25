# Bring it to your city: running a fleet

> DRAFT 2026-11-21, not published. Items marked TODO(Mike) need an answer before this goes out.

One tracker is a project; twenty in other people's businesses is a small operation. This guide covers who does what, how to know a tracker is down before the venue tells you, how to release firmware without breaking trackers nobody is watching, and what a group buy taught us about money and schedules. It is written for any organization, whether you Join ETR's channel or Fork your own ([adopt.md](adopt.md)).

## Volunteer roles

These are suggestions, not ETR's org chart. One person can hold several, but the first two should not be the same person at the same moment: someone has to check the releaser's work.

| Role | Does | Needs |
|---|---|---|
| Release maintainer (Fork only) | Builds firmware, runs the release stages, keeps the update site up | A build machine, the release repo, access to the web host |
| Fleet watcher | Reads the dashboard, follows up offline alerts, keeps the tracker list current | The dashboard, the alert feed |
| Feed operator (if you host transit data) | Runs the transit-data server, watches its schedule syncs and real-time coverage | A server, the API's admin |
| Installers | Flash, configure and install trackers; venue relationship | A laptop with Chrome or Edge, a USB-C cable, [install.md](install.md) |
| Bench testers | Run alpha builds at home where an outage costs nothing | A tracker, willingness to report |
| Build-party lead | Parts list, venue, wiring diagram, helpers | [hardware.md](hardware.md) |
| Printers | Print frames to a shared spec and filament batch | A printer, the print files |
| Shop and money | Store, payouts, refunds, tax, parts orders | Access to the payment account |
| Buyer communications | Scheduled emails to buyers, pickup booking | The order list |

Keep access personal: invite each maintainer to the web host and code host as themselves, and never share one login. Have at least two owners on your code organization. If a maintainer's access token leaks, revoke it and make a new one; nothing else needs to change.

## A fleet dashboard

You cannot visit twenty venues to see whether their trackers are working. ETR built a small dashboard from information the trackers already send. You can build the same thing, or something simpler.

**What a tracker reports, with no extra setup** (ETR firmware, etr.6 and later), each time it connects to the transit-data server:

- a **device ID**: 12 hex characters derived from the board's MAC address, stable across reflashes;
- its **firmware version**;
- its **hardware model** (for example `p25-2x1`);
- its **update channel** (stable, beta or alpha);
- why it last restarted.

Stock upstream firmware older than 3.0 sends no device ID and shows only as a count.

**What ETR's dashboard shows from that:**

- Counts: trackers connected now, by firmware version and by model.
- A row per tracker: online or offline, which stops it watches, firmware, feed, and a site (address or map pin) for trackers in public places.
- **Offline alerts**: for trackers flagged as public, a push notification when one has been offline for 10 minutes, when it comes back, and when its firmware changes.
- **Restarts per tracker per day.** A restart can be told apart from an ordinary network drop on the server side: after a restart the old connection closes within about a minute of the new one; after a silent drop the old one lingers for 15 minutes or more.
- An "On Alpha" tile: how many trackers meant to be on Alpha are actually running the alpha build. It has caught trackers quietly on the wrong channel.

Things that are not reported and must be entered by hand: the panel model when the tracker predates the model header, the venue, and whether it is in a public place.

**Privacy.** ETR's public count shows totals per firmware version only. The transit-data server does not link a tracker to its stops in its normal logs. Decide what you publish before you build the page, and keep the per-tracker dashboard private.

**Simplest version.** If you run your own transit-data server, its connection log already has device ID, version and connect/disconnect times. A script once a minute that keeps the last-seen time per device and sends an alert after 10 minutes offline covers most of the value. TODO(Mike): can ETR share the dashboard code, and can Join orgs see their own trackers on ETR's dashboard?

## Beta discipline

A stable release reaches every tracker on the channel, including ones in businesses where nobody will notice a blank sign for days. ETR uses four stages. Each stage serves the **same binary**: promoting a build re-points the next stage at the exact file the earlier stage ran, and nothing is rebuilt.

1. **Bench.** Flash it over USB to a tracker on your desk. Bench builds have no working update address, so they never update themselves.
2. **Alpha.** A few trackers the team sees every day, in places where an outage costs nothing (by invitation, not offered to the public). At least 3 days.
3. **Beta.** Owners who opted in. At least 7 days, at least 2 or 3 trackers, no problem reports, and no more restarts per tracker per day than the same trackers had on stable.
4. **Stable.** Everyone else.

What a build must pass on the bench before it goes further, on that model's hardware:

- Live departures, correct colours and panel order.
- No clipped letters (a lowercase `j`) and no flicker.
- Settings survive a configurator save and a power cycle.
- **An update from the previous release keeps all settings.**
- 48 hours of uptime.

Rules ETR's tooling enforces, worth keeping in a fork:

- **Never reuse a version number or filename.** Firmware files are cached for a long time at the network edge.
- **Never rename or remove a saved setting.** Settings survive an update only if the new firmware asks for them by the same name, and for a list of options by the same position. Add new options at the end.
- **Stable only gets what beta ran.** Promotion checks it; the only bypass is a rollback to a build that already ran on stable.
- **Rollback = promote an older release.** A tracker installs whatever its channel names if it differs from what it runs, so older works too. Never delete old releases.
- **Write exceptions down.** An emergency patch that skips a stage gets the reason in that release's notes.

Lessons from ETR's own releases:

- **Check what the tracker reports, not what you set.** Trackers set to Alpha in the configurator came up on Stable and installed the older stable build at their first check. The dashboard's channel report caught it.
- **A tracker that falls back to a build too old to read remote channel changes can only be rescued by USB.** Keep alpha trackers somewhere you can reach.
- **Do not rebuild a version that has been on any channel.** If a number has been published, the next change is the next number.
- **Changing a channel used to wait for a restart** (before etr.6). Know which features your oldest trackers in the field lack.

## Group buys

ETR sold trackers as a pre-order group buy: an order window, one bulk parts order, a build party, then booked pickups. Pickup only, no shipping, which removed the worst operating cost, and both events brought in members. These lessons are from a Canadian organization using Square; check the rules where you are.

### The schedule

- **Plan backwards from the build party.** Parts from overseas took about six weeks, which fixes the order date, which fixes when the order window closes. **Never compress the parts lead time.**
- **The order window is the only slack.** Orders arrive in the first 48 hours and the last 48; the middle of a long window is quiet. ETR planned 12 to 16 days.
- **Put every task on an offset from one anchor date** (the day the window opens), not on calendar dates, so a slip is one edit.
- **Watch supplier holidays.** China's National Day (early October) and Chinese New Year both stop shipping for a week or more.
- **Announce a rain date up front.** A late shipment then uses a contingency buyers already know about, instead of breaking a promise.
- **Do not go silent.** Silence for six weeks is what produces chargebacks, not delay itself. ETR scheduled four buyer emails across the campaign.

### The money

- **A payout hold kills a campaign, not fees.** A brand-new payment account taking a burst of pre-orders with nothing delivered for weeks is exactly what risk systems freeze. If the parts money is frozen on order day, the campaign collapses. Before opening the window: call the payment processor and put the campaign on record, warm the account with small real transactions first, and do not plan to spend all of the take on day one.
- **Most of the money goes back out.** At ETR's prices about 61% of gross sales went to the parts order a few weeks after the window closed. That is the sum a hold applies to.
- **Scale barely helps per-unit profit.** ETR's costing showed about 6% more profit per tracker for seven times the volume. A minimum order is about volunteer time, not about losing money.
- **Know your tax threshold.** In Canada the GST small-supplier threshold is $30,000 over four quarters, and add-ons and any other taxable sales count toward it. ETR's batch cap was set from it.
- **Consumer law and chargebacks.** Alberta lets a buyer cancel and get a refund if delivery is 30 days late, and card chargebacks can arrive about 120 days after the charge. Check your province's rules.

### The store (Square, in Canada)

- **Payment links cannot do pickup on a Canadian account**, only shipping, even though Square's Canadian help page describes a pickup option. Use the free Square Online site, which supports pickup.
- **Do not use the "$0 shipping" workaround.** It collects a mailing address and tells buyers their tracker is coming in the post.
- **Buyer choices are modifiers, not variations.** Inventory is tracked per variation, so variations split your batch cap. Use variations only for a real price or parts difference (say a 2x1 against a 2x2).
- **The stock quantity is your batch cap** and closes the sale by itself. **Square does not close a listing on a date**; that is a manual step with a calendar reminder.
- **Free-text questions at checkout are not available**; collect anything open-ended in the pickup booking form later.
- **Square Appointments' free tier is one staff member at one location.** For several volunteers at several pickup spots, a free scheduling tool does the job.
- **Mark each order fulfilled at handoff.** It is your proof of delivery if a chargeback arrives.
- **Never name a store location after a dated event.** Locations are permanent; the date goes stale.
- **No mains adapter in the box** simplified the product: any standard USB-C charger works, and an adapter can be an add-on.

### The build

- **One panel listing, one order, one batch,** so the whole build party runs off one wiring diagram ([hardware.md](hardware.md)).
- **Fit-check one printed frame against a real panel** before volunteers print the rest, and use one filament batch.
- Know your printer capacity early. ETR's plate of 8 frame halves (4 trackers) took about 23 hours, so a 40-tracker order is three weeks of near-continuous printing. Order filament with the parts.

### Licensing before you sell

The firmware YAML is licensed CC BY-NC-SA (NonCommercial). Selling trackers needs the upstream authors' permission. ETR has it for itself and other Canadian transit advocacy organizations, but that permission is not yet stated publicly. See [adopt.md](adopt.md). TODO(Mike): what should another org do to be covered before it opens a sale?

See also: [adopt.md](adopt.md), [hardware.md](hardware.md), [install.md](install.md).
