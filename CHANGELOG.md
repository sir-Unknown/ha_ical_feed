# Changelog

The release notes of each version. Home Assistant shows them in the update of the integration, under **Settings → Updates**.

## 0.5.3

Requires Home Assistant 2026.12.2 or newer.

### What changes for you

- A calendar app that keeps polling the link of a disabled feed no longer counts toward an IP ban, and the link with its secret no longer shows in the log. The link answers that the feed is unavailable until you enable it again.
- The secret of a feed link no longer shows in the log of Home Assistant, also not with debug logging on. You can share a debug log without giving away your feeds.

## 0.5.2

Requires Home Assistant 2026.12.2 or newer.

### What changes for you

- The integration now declares the `python-dateutil` package it needs, so it keeps loading when other packages change.
- Invisible characters in an event, for example from pasted text, no longer make some calendar apps refuse the whole feed.

## 0.5.1

Requires Home Assistant 2026.12.2 or newer.

### What changes for you

- You now choose the name of a feed when you create it. A feed called "Family" gets a sensor called "Family last request". Change the name later in the options of the feed.
- The feed links show in full, on several lines, so they are easier to select and copy.

## 0.5.0

Requires Home Assistant 2026.12.2 or newer.

### What changes for you

- The feed link now ends in `feeds.ics` for every feed, and you can no longer choose a link name. The secret in the link tells feeds apart.
- The feed link now starts with `/api/ical_feed/` instead of `/ical/`. The old link stops working: copy the new link from **Configure** and subscribe again in your calendar app.
- A feed no longer has a device. Its **Last request** sensor is listed under the integration, named after the feed. The entity ID stays the same.
- After creating a feed, Home Assistant shows the feed link right away.

## 0.4.2

Requires Home Assistant 2026.12.2 or newer.

### Improved

- The description of the integration in the Marketplace is shorter and easier to read.

## 0.4.1

Requires Home Assistant 2026.12.2 or newer.

### What changes for you

- The name at the end of the feed link is fixed when you create the feed; you can no longer change it in the options. Your current link keeps working.

## 0.4.0

Requires Home Assistant 2026.12.2 or newer.

### What changes for you

- Each feed now has a device with a **Last request** sensor. Use it in an automation to get a warning when your calendar app stops syncing.
- The time window of a feed now covers whole days, from midnight to midnight. The first and last day of the window can show a few more events than before.

### New

- Choose which events a feed includes: all events, only events with a time, or only all-day events.
- Leave out tentative events.
- The colors you chose for your calendars reach Apple Calendar and other apps that support them.

### Improved

- A feed only changes when its events change, so calendar apps that check it get `304 Not Modified` and download less.
- A moved or changed occurrence of a recurring event stays part of its series in calendar apps.

## 0.3.0

Requires Home Assistant 2026.12.2 or newer.

### What changes for you

- **Create a new feed link** moved from the options to **Reconfigure** in the menu of the feed.
- Existing feed links keep working; they still end in `feed.ics`.
- Times of single events are now published in UTC. Calendar apps show them in your own time zone.

### New

- Publish several calendars in one feed.
- Choose the name at the end of the feed link, like `family.ics`.
- Recurring events are published as one series.
- Show the calendar name before each title, or only show busy times.
- A `webcal://` subscription link in the options opens the subscription directly in Apple Calendar and Outlook.
- Replaced and deleted links answer `410 Gone`, so calendar apps stop polling them. Guessing links counts toward the IP ban of Home Assistant.
- A renamed calendar stays in the feed, and a repair issue appears when a calendar is removed or disabled.
- The diagnostics show when the feed was last requested, and by which app.

### Fixed

- Long lines are folded, as calendar apps expect.
- Occurrences of a recurring event no longer overwrite each other.
- A secret with special characters in the link no longer causes an error.
