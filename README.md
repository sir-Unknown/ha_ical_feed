<!-- ha-marketplace:exclude-start -->
<img src="custom_components/ical_feed/brand/icon.png" alt="iCal feed icon" width="96" align="right">
<!-- ha-marketplace:exclude-end -->

# iCal feed

<!-- ha-marketplace:exclude-start -->
[![Validate](https://github.com/sir-Unknown/ha_ical_feed/actions/workflows/validate.yaml/badge.svg)](https://github.com/sir-Unknown/ha_ical_feed/actions/workflows/validate.yaml)
[![Tests](https://github.com/sir-Unknown/ha_ical_feed/actions/workflows/tests.yaml/badge.svg)](https://github.com/sir-Unknown/ha_ical_feed/actions/workflows/tests.yaml)
<!-- ha-marketplace:exclude-end -->

Custom Home Assistant integration that publishes one or more calendars as a read-only ICS feed, so you can subscribe to them in Google Calendar, Apple Calendar, Outlook, or any other calendar app. This document contains English instructions first and a Dutch translation afterwards.

Requires Home Assistant 2026.12.2 or newer.

---

## English

### Features

- Merges one or more calendar entities into a single ICS feed on a secret path (`/ical/<secret>/<name>.ics`), without authentication.
- Limits the feed to a time window (days in the past and in the future).
- Publishes recurring events as one series, so calendar apps show them as such.
- Optionally puts the calendar name before each title, or only shows busy times.
- Filters on all-day or timed events, and can leave out tentative events.
- Passes on the colors of the calendars to calendar apps that support them.
- Shows in a sensor when a calendar app last requested the feed.
- Follows renamed calendars, and raises a repair issue when a calendar is removed or disabled.
- Answers `410 Gone` for replaced and deleted links, so calendar apps stop polling them. Guessing links counts toward the IP ban of Home Assistant.
- Supports conditional requests (`ETag`, `Last-Modified`), `HEAD` requests, and compression, so calendar apps only download changes.

### Use cases

- Show the family calendar of Home Assistant on your phone, next to your work calendar.
- Share the waste collection or school calendar with people who do not use Home Assistant.
- Share when you are busy, without the details, with a colleague or partner.
- Combine several calendars into one subscription.

<!-- ha-marketplace:exclude-start -->
### Installation

#### Via the Marketplace

1. Open the repository in the Marketplace of your Home Assistant:

   [![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=sir-Unknown&repository=ha_ical_feed&category=integration)

2. Install **iCal feed**.
3. Continue with the setup:

   [![Open your Home Assistant instance and start setting up iCal feed.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=ical_feed)

#### Manual

1. Copy `custom_components/ical_feed` to the `custom_components` folder of your Home Assistant installation.
2. Restart Home Assistant so the integration loads.
<!-- ha-marketplace:exclude-end -->

### Setup

1. Open **Settings → Devices & services** and select **Add integration**.
2. Pick **iCal feed**.
3. Fill in the form and submit. A long secret for the feed link is generated automatically.

| Parameter | Description |
| --- | --- |
| Calendars | The calendar entities whose events appear in the feed. |
| Link name | The file name at the end of the feed link, like `family` in `…/family.ics`. Leave empty to name it after the calendars. |
| Days in the past | How many days before today the feed includes (0-365, default 7). |
| Days in the future | How many days after today the feed includes (0-365, default 30). |

The feed is named after its calendars. To change the name that calendar apps show, rename the feed entry in Home Assistant.

You can create several feeds, for example one per person, but each set of calendars only once.

#### Options

Select **Configure** on the feed to:

| Option | Description |
| --- | --- |
| Feed link | The link to subscribe to (read-only). |
| Subscription link | The same link with `webcal://`, which opens the subscription directly in Apple Calendar and Outlook (read-only). |
| Calendars, link name, days | As in the setup. A new link name changes the link, so subscribe to the new link in your calendar apps. |
| Events | All events, only events with a time, or only all-day events, for example for a feed of birthdays and holidays. |
| Leave out tentative events | Leaves out events that are not confirmed yet. |
| Show calendar name in titles | Puts the calendar name before each title, like `[Work] Planning`. |
| Only show busy times | Hides titles, descriptions, and locations. Each event shows the name of its calendar instead. |

#### Create a new feed link

Anyone who knows the link can read the feed. If the link leaked, select **Reconfigure** in the menu of the feed. Home Assistant creates a new secret, and the old link answers `410 Gone`. Subscribe to the new link from the options in your calendar apps.

### Using the feed

The feed lives at `/ical/<secret>/<name>.ics`. The options show the full link, based on the external URL of Home Assistant when it is set, for example:

```
https://example.duckdns.org/ical/SECRET/family.ics
```

Feeds created before version 0.2.0 keep their link ending in `feed.ics`.

Calendar apps need to reach Home Assistant at that address; a link with an internal address only works inside your home network.

#### Subscribe in your calendar app

| App | How |
| --- | --- |
| Apple Calendar (iPhone, iPad, Mac) | Open the subscription link (`webcal://…`) on the device, or choose **File → New calendar subscription** on a Mac and paste the feed link. |
| Google Calendar | On a computer, open [calendar.google.com](https://calendar.google.com), select **+** next to **Other calendars**, choose **From URL**, and paste the feed link. The app on your phone cannot add a calendar by link, but shows it once you turn on **Sync** for it in its settings. |
| Outlook | Choose **Add calendar → Subscribe from web**, and paste the feed link. |
| Android without Google | An app like ICSx⁵ subscribes to the feed link directly. |

### Data updates

The feed is generated when a calendar app requests it, and reused for 30 seconds. It only changes when the events change, so calendar apps that check it again get `304 Not Modified`. The time window covers whole days, from midnight to midnight.

The feed asks calendar apps to check every 15 minutes, but each app decides for itself: Google Calendar can take up to 24 hours, Apple Calendar lets you choose the interval.

#### Colors

The feed passes on the color you chose for a calendar in Home Assistant. Apple Calendar uses the color of the first calendar for the whole feed, and some apps, like Thunderbird, also color each event after its calendar. Google Calendar and Outlook ignore the colors of a feed.

#### Last request sensor

Each feed has a device with a **Last request** sensor: when a calendar app last requested the feed. Use it in an automation to get a warning when your calendar app stopped syncing, for example when the sensor is older than a day.

### Known limitations

- The feed is read-only; changes in a calendar app do not reach Home Assistant.
- A recurring event shows as a series from its first to its last occurrence in the time window. A moved or changed occurrence replaces its time in the series.
- When two calendars contain the same event (the same UID), the feed includes it once.
- Single events are published in UTC, recurring events in the time zone of Home Assistant; calendar apps show both in your own time zone.

### Troubleshooting

- **The calendar app cannot load the feed:** open the link in a browser outside your home network. A `404` means the secret or link name is wrong, or the feed is disabled. A `410` means the link was replaced or the feed deleted.
- **Events are missing:** check the time window in the options, and whether the calendar shows the event in Home Assistant.
- **A calendar is unavailable:** Home Assistant logs `Calendar … is unavailable` once and serves the other calendars. When it recovers, it logs `Calendar … is available again`.
- **A notification about a failed login:** someone requested a feed with a wrong secret, for example a calendar app with an outdated link.
- Download the diagnostics of the feed from its menu. They show the link with a masked secret, when the feed was last requested, and by which app.
- If a calendar of the feed is removed or disabled, a repair issue appears in **Settings → System → Repairs**. Select it to choose other calendars.

### Removal

1. Open **Settings → Devices & services → iCal feed**.
2. Select the menu of the feed, then **Delete**. The feed link answers `410 Gone` from then on.
3. To remove the integration completely, remove it in **Settings → Marketplace** (or delete `custom_components/ical_feed`) and restart Home Assistant.

### Development

```bash
uv sync
uv run pytest --cov=custom_components.ical_feed
uv run ruff check . && uv run ruff format --check .
uv run mypy
```

Run `uv run pre-commit install` once to run ruff and mypy before every commit.

GitHub Actions run the same checks on every push, together with hassfest and the Marketplace validation, and every week against the newest Home Assistant beta.

To publish a release:

1. Set `version` in `manifest.json`, and `homeassistant` in `hacs.json` when the release needs a newer Home Assistant.
2. Add a section for the version to `CHANGELOG.md`. It becomes the release notes that users read under **Settings → Updates**; put what users have to do first.
3. Push a tag like `v0.4.0`. A tag like `v0.5.0b1` becomes a pre-release, which only reaches users who turned on pre-releases.

---

## Nederlands

Werkt met Home Assistant 2026.12.2 of nieuwer.

### Functies

- Voegt één of meer kalenderentiteiten samen in één ICS-feed op een geheim pad (`/ical/<secret>/<naam>.ics`), zonder authenticatie.
- Beperkt de feed tot een tijdvenster (dagen terug en vooruit).
- Publiceert herhalende afspraken als één reeks, zodat agenda-apps ze ook zo tonen.
- Zet desgewenst de kalendernaam vóór elke titel, of toont alleen bezette tijden.
- Filtert op hele-dag-afspraken of afspraken met een tijd, en kan voorlopige afspraken weglaten.
- Geeft de kleuren van de kalenders door aan agenda-apps die dat ondersteunen.
- Toont in een sensor wanneer een agenda-app de feed voor het laatst ophaalde.
- Volgt hernoemde kalenders en maakt een reparatie-item aan als een kalender wordt verwijderd of uitgeschakeld.
- Antwoordt `410 Gone` op vervangen en verwijderde links, zodat agenda-apps stoppen met ophalen. Links raden telt mee voor de IP-blokkade van Home Assistant.
- Ondersteunt conditionele verzoeken (`ETag`, `Last-Modified`), `HEAD`-verzoeken en compressie, zodat agenda-apps alleen wijzigingen downloaden.

<!-- ha-marketplace:exclude-start -->
### Installatie

#### Via de Marketplace

1. Open de repository in de Marketplace van je Home Assistant met de knop hierboven.
2. Installeer **iCal feed**.
3. Ga verder met de configuratie via de knop hierboven, of via **Instellingen → Apparaten & diensten**.

#### Handmatig

1. Kopieer `custom_components/ical_feed` naar de map `custom_components` van je Home Assistant-installatie.
2. Herstart Home Assistant zodat de integratie wordt geladen.
<!-- ha-marketplace:exclude-end -->

### Configuratie

1. Ga naar **Instellingen → Apparaten & diensten** en kies **Integratie toevoegen**.
2. Kies **iCal feed**.
3. Vul het formulier in. Er wordt automatisch een lang geheim voor de feed-link gemaakt.

| Instelling | Uitleg |
| --- | --- |
| Kalenders | De kalenderentiteiten waarvan de afspraken in de feed komen. |
| Naam in de link | De bestandsnaam aan het eind van de feed-link, zoals `gezin` in `…/gezin.ics`. Laat leeg om de namen van de kalenders te gebruiken. |
| Dagen terug | Hoeveel dagen vóór vandaag de feed bevat (0-365, standaard 7). |
| Dagen vooruit | Hoeveel dagen na vandaag de feed bevat (0-365, standaard 30). |

De feed krijgt de namen van zijn kalenders. Wil je een andere naam in je agenda-app, hernoem dan de feed in Home Assistant.

#### Opties

Kies **Configureren** bij de feed:

| Optie | Uitleg |
| --- | --- |
| Feed-link | De link om je op te abonneren (alleen-lezen). |
| Abonnementslink | Dezelfde link met `webcal://`, die het abonnement direct opent in Apple Agenda en Outlook (alleen-lezen). |
| Kalenders, naam, dagen | Zoals bij de configuratie. Een nieuwe naam verandert de link, dus abonneer je agenda-apps daarna op de nieuwe link. |
| Afspraken | Alle afspraken, alleen afspraken met een tijd, of alleen hele-dag-afspraken, bijvoorbeeld voor een feed met verjaardagen en feestdagen. |
| Voorlopige afspraken weglaten | Laat afspraken weg die nog niet bevestigd zijn. |
| Kalendernaam in titels | Zet de kalendernaam vóór elke titel, zoals `[Werk] Planning`. |
| Alleen bezette tijden tonen | Verbergt titels, omschrijvingen en locaties. Elke afspraak toont in plaats daarvan de naam van zijn kalender. |

#### Nieuwe feed-link maken

Iedereen met de link kan de feed lezen. Is de link uitgelekt, kies dan **Opnieuw configureren** in het menu van de feed. De oude link antwoordt daarna `410 Gone`; abonneer je agenda-apps op de nieuwe link uit de opties.

### Feed gebruiken

De feed staat op `/ical/<secret>/<naam>.ics`. De opties tonen de volledige link, op basis van de externe URL van Home Assistant als die is ingesteld. Agenda-apps moeten Home Assistant op dat adres kunnen bereiken. Feeds van vóór versie 0.2.0 houden hun link die eindigt op `feed.ics`.

#### Abonneren in je agenda-app

| App | Hoe |
| --- | --- |
| Apple Agenda (iPhone, iPad, Mac) | Open de abonnementslink (`webcal://…`) op het apparaat, of kies op een Mac **Archief → Nieuw agenda-abonnement** en plak de feed-link. |
| Google Agenda | Open op een computer [calendar.google.com](https://calendar.google.com), kies **+** naast **Andere agenda's**, kies **Via URL** en plak de feed-link. De app op je telefoon kan geen agenda via een link toevoegen, maar toont hem zodra je in de instellingen **Synchroniseren** aanzet. |
| Outlook | Kies **Agenda toevoegen → Abonneren via internet** en plak de feed-link. |
| Android zonder Google | Een app als ICSx⁵ abonneert zich direct op de feed-link. |

De feed verandert alleen als de afspraken veranderen; agenda-apps die opnieuw kijken krijgen anders `304 Not Modified`. Het tijdvenster bestaat uit hele dagen, van middernacht tot middernacht. De feed vraagt agenda-apps om elke 15 minuten te kijken, maar elke app bepaalt dat zelf; bij Google Agenda kan het tot 24 uur duren.

De feed geeft de kleur door die je in Home Assistant voor een kalender koos. Apple Agenda gebruikt de kleur van de eerste kalender voor de hele feed; Google Agenda en Outlook negeren kleuren uit een feed.

Elke feed heeft een apparaat met de sensor **Laatst opgehaald**: wanneer een agenda-app de feed voor het laatst opvroeg. Gebruik die in een automatisering om een waarschuwing te krijgen als je agenda-app stopt met synchroniseren.

### Bekende beperkingen

- De feed is alleen-lezen.
- Een herhalende afspraak staat als reeks in de feed, van het eerste tot het laatste exemplaar in het tijdvenster. Een verplaatst of gewijzigd exemplaar vervangt zijn tijd in de reeks.
- Staat dezelfde afspraak (dezelfde UID) in twee kalenders, dan staat hij één keer in de feed.
- Losse afspraken staan in UTC in de feed, reeksen in de tijdzone van Home Assistant; agenda-apps tonen beide in je eigen tijdzone.

### Problemen oplossen

- Open de link in een browser buiten je thuisnetwerk. Een `404` betekent een verkeerd geheim, een verkeerde naam in de link of een uitgeschakelde feed. Een `410` betekent dat de link is vervangen of de feed verwijderd.
- Een onbereikbare kalender wordt één keer gelogd (`Calendar … is unavailable`); de andere kalenders blijven in de feed.
- Een melding over een mislukte login betekent dat iemand de feed met een verkeerd geheim opvroeg, bijvoorbeeld een agenda-app met een verouderde link.
- De diagnostiek van de feed toont de link met gemaskeerd geheim, wanneer de feed voor het laatst is opgehaald en door welke app.
- Wordt een kalender verwijderd of uitgeschakeld, dan verschijnt een reparatie-item onder **Instellingen → Systeem → Reparaties**.

### Verwijderen

Kies in het menu van de feed **Verwijderen**; de link antwoordt daarna `410 Gone`. Verwijder daarna eventueel de integratie onder **Instellingen → Marketplace** en herstart Home Assistant.
