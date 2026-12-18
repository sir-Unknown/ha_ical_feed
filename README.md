# iCal feed

Custom Home Assistant integration that publishes one or more calendars as a read-only ICS feed, so you can subscribe to them in Google Calendar, Apple Calendar, Outlook, or any other calendar app. This document contains English instructions first and a Dutch translation afterwards.

Requires Home Assistant 2026.12.2 or newer.

---

## English

### Features

- Merges one or more calendar entities into a single ICS feed on a secret path (`/ical/<secret>/<name>.ics`), without authentication.
- Limits the feed to a time window (days in the past and in the future).
- Follows renamed calendars, and raises a repair issue when a calendar is removed or disabled.
- Supports conditional requests (`ETag`, `Last-Modified`), so calendar apps only download changes.

### Use cases

- Show the family calendar of Home Assistant on your phone, next to your work calendar.
- Share the waste collection or school calendar with people who do not use Home Assistant.
- Combine several calendars into one subscription.

### Installation

#### Via HACS

1. Add this repository (`https://github.com/sir-Unknown/ha_ical_feed`) as a custom integration in HACS.
2. Install **iCal feed**, restart Home Assistant, and continue with the setup.

#### Manual

1. Copy `custom_components/ical_feed` to the `custom_components` folder of your Home Assistant installation.
2. Restart Home Assistant so the integration loads.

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

- Copy the feed link (read-only field).
- Change the calendars, the link name, and the time window. A new link name changes the link, so subscribe to the new link in your calendar apps.

#### Create a new feed link

Anyone who knows the link can read the feed. If the link leaked, select **Reconfigure** in the menu of the feed. Home Assistant creates a new secret, and the old link stops working. Subscribe to the new link from the options in your calendar apps.

### Using the feed

The feed lives at `/ical/<secret>/<name>.ics`. The options show the full link, based on the external URL of Home Assistant when it is set, for example:

```
https://example.duckdns.org/ical/SECRET/family.ics
```

Feeds created before version 0.2.0 keep their link ending in `feed.ics`.

Calendar apps need to reach Home Assistant at that address; a link with an internal address only works inside your home network.

### Data updates

The feed is generated when a calendar app requests it, and reused for 30 seconds. How often a calendar app checks for changes is up to the app: Google Calendar can take up to 24 hours, Apple Calendar lets you choose the interval.

### Known limitations

- The feed is read-only; changes in a calendar app do not reach Home Assistant.
- Recurring events are published as separate events, not as one series.
- When two calendars contain the same event (the same UID), the feed includes it once.
- Times are published in UTC; calendar apps show them in your own time zone.

### Troubleshooting

- **The calendar app cannot load the feed:** open the link in a browser outside your home network. A `404` means the secret or link name is wrong, or the feed is disabled.
- **Events are missing:** check the time window in the options, and whether the calendar shows the event in Home Assistant.
- **A calendar is unavailable:** Home Assistant logs `Calendar … is unavailable` once and serves the other calendars. When it recovers, it logs `Calendar … is available again`.
- Download the diagnostics of the feed from its menu; the secret is masked.
- If a calendar of the feed is removed or disabled, a repair issue appears in **Settings → System → Repairs**. Select it to choose other calendars.

### Removal

1. Open **Settings → Devices & services → iCal feed**.
2. Select the menu of the feed, then **Delete**. The feed link stops working immediately.
3. To remove the integration completely, remove it in HACS (or delete `custom_components/ical_feed`) and restart Home Assistant.

### Development

```bash
uv sync
uv run pytest --cov=custom_components.ical_feed
uv run ruff check . && uv run ruff format --check .
uv run mypy
```

---

## Nederlands

Werkt met Home Assistant 2026.12.2 of nieuwer.

### Functies

- Voegt één of meer kalenderentiteiten samen in één ICS-feed op een geheim pad (`/ical/<secret>/<naam>.ics`), zonder authenticatie.
- Beperkt de feed tot een tijdvenster (dagen terug en vooruit).
- Volgt hernoemde kalenders en maakt een reparatie-item aan als een kalender wordt verwijderd of uitgeschakeld.
- Ondersteunt conditionele verzoeken (`ETag`, `Last-Modified`), zodat agenda-apps alleen wijzigingen downloaden.

### Installatie

#### Via HACS

1. Voeg deze repository (`https://github.com/sir-Unknown/ha_ical_feed`) toe als aangepaste integratie in HACS.
2. Installeer **iCal feed**, herstart Home Assistant en ga verder met de configuratie.

#### Handmatig

1. Kopieer `custom_components/ical_feed` naar de map `custom_components` van je Home Assistant-installatie.
2. Herstart Home Assistant zodat de integratie wordt geladen.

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

Kies **Configureren** bij de feed om:

- De feed-link te kopiëren (alleen-lezen).
- De kalenders, de naam in de link en het tijdvenster aan te passen. Een nieuwe naam verandert de link, dus abonneer je agenda-apps daarna op de nieuwe link.

#### Nieuwe feed-link maken

Iedereen met de link kan de feed lezen. Is de link uitgelekt, kies dan **Opnieuw configureren** in het menu van de feed. De oude link werkt daarna niet meer; abonneer je agenda-apps op de nieuwe link uit de opties.

### Feed gebruiken

De feed staat op `/ical/<secret>/<naam>.ics`. De opties tonen de volledige link, op basis van de externe URL van Home Assistant als die is ingesteld. Agenda-apps moeten Home Assistant op dat adres kunnen bereiken. Feeds van vóór versie 0.2.0 houden hun link die eindigt op `feed.ics`.

Een agenda-app bepaalt zelf hoe vaak hij de feed ophaalt; bij Google Agenda kan dat tot 24 uur duren.

### Bekende beperkingen

- De feed is alleen-lezen.
- Herhalende afspraken staan als losse afspraken in de feed.
- Staat dezelfde afspraak (dezelfde UID) in twee kalenders, dan staat hij één keer in de feed.
- Tijden staan in UTC in de feed; agenda-apps tonen ze in je eigen tijdzone.

### Problemen oplossen

- Open de link in een browser buiten je thuisnetwerk. Een `404` betekent een verkeerd geheim, een verkeerde naam in de link of een uitgeschakelde feed.
- Een onbereikbare kalender wordt één keer gelogd (`Calendar … is unavailable`); de andere kalenders blijven in de feed.
- De diagnostiek van de feed toont de link met gemaskeerd geheim.
- Wordt een kalender verwijderd of uitgeschakeld, dan verschijnt een reparatie-item onder **Instellingen → Systeem → Reparaties**.

### Verwijderen

Kies in het menu van de feed **Verwijderen**; de link werkt direct niet meer. Verwijder daarna eventueel de integratie in HACS en herstart Home Assistant.
