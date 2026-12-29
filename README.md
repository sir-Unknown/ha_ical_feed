<!-- ha-marketplace:exclude-start -->
<img src="custom_components/ical_feed/brand/icon.png" alt="iCal feed icon" width="96" align="right">
<!-- ha-marketplace:exclude-end -->

# iCal feed

Subscribe to your Home Assistant calendars in Google Calendar, Apple Calendar, Outlook, or any other calendar app.

<!-- ha-marketplace:exclude-start -->
[![Validate](https://github.com/sir-Unknown/ha_ical_feed/actions/workflows/validate.yaml/badge.svg)](https://github.com/sir-Unknown/ha_ical_feed/actions/workflows/validate.yaml)
[![Tests](https://github.com/sir-Unknown/ha_ical_feed/actions/workflows/tests.yaml/badge.svg)](https://github.com/sir-Unknown/ha_ical_feed/actions/workflows/tests.yaml)

[![Open this repository in the Marketplace of your Home Assistant.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=sir-Unknown&repository=ha_ical_feed&category=integration)
[![Start setting up iCal feed.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=ical_feed)
<!-- ha-marketplace:exclude-end -->

## What you get

- **One link, all your calendars.** Combine any calendars of Home Assistant in one feed.
- **Always up to date.** Calendar apps pick up changes by themselves.
- **Private when you want.** Share only when you are busy, without titles or places.
- **Safe link.** A long secret protects the feed; replace it any time.

## What you can use it for

- **Your home calendars on your phone.** See the calendars of Home Assistant next to your own appointments, without opening Home Assistant.
- **Share when you are busy.** Give someone a feed with only your busy times. They do not need a Home Assistant account.
- **A calendar of special days.** Make a feed with only all-day events, for birthdays, holidays, or waste collection.

## Set up

1. Add **iCal feed** under **Settings → Devices & services**.
2. Pick your calendars.
3. Copy the link from **Configure** and subscribe to it in your calendar app.

| When you add a feed | |
| --- | --- |
| Name | The name of the feed in Home Assistant. A feed called "Family" gets a sensor called "Family last request". |
| Calendars | The calendars in the feed. |
| Days in the past / future | How far back and ahead the feed goes. Default: 7 and 30 days. |

You can change these later under **Configure**, together with the settings below.

| Under **Configure** | |
| --- | --- |
| Feed link | The link to subscribe to. |
| Subscription link | The same link as `webcal://`, which opens Apple Calendar or Outlook directly. |
| Events | All events, only timed events, or only all-day events. |
| Leave out tentative events | Hide events that are not confirmed yet. |
| Show calendar name in titles | Titles like `[Work] Planning`. |
| Only show busy times | Hide titles, descriptions, and places. |

Need a new link? Choose **Reconfigure** in the menu of the feed. The old link stops working right away.

## Subscribe in your calendar app

| App | How |
| --- | --- |
| Apple Calendar | Open the subscription link on your iPhone, iPad, or Mac. |
| Google Calendar | On a computer: [calendar.google.com](https://calendar.google.com) → **+** next to **Other calendars** → **From URL**. |
| Outlook | **Add calendar → Subscribe from web**. |
| Android without Google | Use an app like ICSx⁵. |

Calendar apps must be able to reach your Home Assistant, so use a link with your external address.

## What the integration adds

- **Feed:** the title, time, description, place, and status of each event. Recurring events appear as a series, like in the original calendar.
- **Last request sensor:** shows when a calendar app last fetched the feed. Each feed has its own sensor.
- **Repair:** tells you when a calendar of the feed is gone, and lets you choose other calendars.
- **Diagnostics:** the settings and status of the feed, without the secret in the link.

## How the feed updates

Home Assistant builds the feed when a calendar app asks for it, with the events your calendars have at that moment. Requests within 30 seconds get the same feed.

Calendar apps decide how often they look. Google Calendar can take up to a day.

## Example: get a message when syncing stops

This automation shows a notification when no calendar app fetched the feed for two days. Replace `sensor.family_last_request` with the sensor of your feed.

```yaml
alias: "Calendar feed stopped syncing"
triggers:
  - trigger: time
    at:
      entity_id: sensor.family_last_request
      offset: "48:00:00"
actions:
  - action: persistent_notification.create
    data:
      title: "Calendar feed"
      message: "No calendar app fetched the feed for two days."
```

## Known limitations

- **Read-only:** changes in your calendar app do not go back to Home Assistant.
- **Limited period:** a feed goes at most 365 days back and 365 days ahead.
- **No reminders or guests:** the feed does not include them. Set reminders in your calendar app.
- **Colors:** the colors of your calendars show in Apple Calendar. Other apps may ignore them.
- **Calendars that do not respond** are left out of the feed until they work again.

## Remove the integration

1. Under **Settings → Devices & services → iCal feed**, open the menu (⋮) of each feed and choose **Delete**. This also removes the sensor of the feed.
2. After you delete the last feed, Home Assistant asks if you want to uninstall the integration. Confirm. You can also do this later: under **Settings → Marketplace**, open **iCal feed**, select the menu (⋮), and choose **Uninstall**.
3. If a repair under **Settings → System → Repairs** asks for a restart, restart Home Assistant to finish.
4. Unsubscribe from the link in your calendar apps. A deleted feed answers with `410`, so apps that still use the link show an error.

Your calendars in Home Assistant stay as they are.

## Something not working?

- **Open the link in a browser.** `404` means a wrong link, `410` means the link was replaced or the feed deleted, `503` means the feed is disabled or failed to load.
- **A calendar is missing?** Home Assistant shows a repair under **Settings → System → Repairs**.
- **Still stuck?** Download the diagnostics of the feed and [open an issue](https://github.com/sir-Unknown/ha_ical_feed/issues).

<details>
<summary><strong>Nederlands</strong></summary>

## Wat je krijgt

- **Eén link, al je kalenders.** Combineer kalenders uit Home Assistant in één feed.
- **Altijd actueel.** Agenda-apps halen wijzigingen zelf op.
- **Privé als je wilt.** Deel alleen wanneer je bezet bent, zonder titels of plaatsen.
- **Veilige link.** Een lang geheim beschermt de feed; vervang het wanneer je wilt.

## Waar je het voor gebruikt

- **De kalenders van thuis op je telefoon.** Zie de kalenders van Home Assistant naast je eigen afspraken, zonder Home Assistant te openen.
- **Delen wanneer je bezet bent.** Geef iemand een feed met alleen je bezette tijden. Diegene heeft geen Home Assistant-account nodig.
- **Een agenda met bijzondere dagen.** Maak een feed met alleen hele dagen, voor verjaardagen, feestdagen of de afvalkalender.

## Instellen

1. Voeg **iCal feed** toe onder **Instellingen → Apparaten & diensten**.
2. Kies je kalenders.
3. Kopieer de link onder **Configureren** en abonneer je erop in je agenda-app.

| Bij het toevoegen | |
| --- | --- |
| Naam | De naam van de feed in Home Assistant. Een feed met de naam "Familie" krijgt een sensor "Familie laatst opgehaald". |
| Kalenders | De kalenders in de feed. |
| Dagen terug / vooruit | Hoe ver de feed terug en vooruit gaat. Standaard: 7 en 30 dagen. |

Je kunt dit later wijzigen onder **Configureren**, samen met de instellingen hieronder.

| Onder **Configureren** | |
| --- | --- |
| Feed-link | De link om je op te abonneren. |
| Abonnementslink | Dezelfde link als `webcal://`, die Apple Agenda of Outlook direct opent. |
| Afspraken | Alle afspraken, alleen met een tijd, of alleen hele dagen. |
| Voorlopige afspraken weglaten | Verberg afspraken die nog niet bevestigd zijn. |
| Kalendernaam in titels | Titels zoals `[Werk] Planning`. |
| Alleen bezette tijden tonen | Verberg titels, omschrijvingen en plaatsen. |

Nieuwe link nodig? Kies **Opnieuw configureren** in het menu van de feed. De oude link werkt direct niet meer.

## Abonneren in je agenda-app

| App | Hoe |
| --- | --- |
| Apple Agenda | Open de abonnementslink op je iPhone, iPad of Mac. |
| Google Agenda | Op een computer: [calendar.google.com](https://calendar.google.com) → **+** naast **Andere agenda's** → **Via URL**. |
| Outlook | **Agenda toevoegen → Abonneren via internet**. |
| Android zonder Google | Gebruik een app zoals ICSx⁵. |

Agenda-apps moeten je Home Assistant kunnen bereiken, dus gebruik een link met je externe adres.

## Wat de integratie toevoegt

- **Feed:** de titel, tijd, omschrijving, plaats en status van elke afspraak. Herhalende afspraken verschijnen als reeks, net als in de oorspronkelijke kalender.
- **Sensor Laatst opgehaald:** laat zien wanneer een agenda-app de feed voor het laatst ophaalde. Elke feed heeft een eigen sensor.
- **Reparatie:** meldt dat een kalender van de feed weg is, en laat je andere kalenders kiezen.
- **Diagnostiek:** de instellingen en status van de feed, zonder het geheim in de link.

## Hoe de feed bijwerkt

Home Assistant maakt de feed op het moment dat een agenda-app erom vraagt, met de afspraken die dan in je kalenders staan. Aanvragen binnen 30 seconden krijgen dezelfde feed.

Agenda-apps bepalen zelf hoe vaak ze kijken. Bij Google Agenda kan dat een dag duren.

## Voorbeeld: een melding als synchroniseren stopt

Deze automatisering toont een melding als twee dagen lang geen agenda-app de feed heeft opgehaald. Vervang `sensor.familie_laatst_opgehaald` door de sensor van jouw feed.

```yaml
alias: "Agenda-feed synchroniseert niet meer"
triggers:
  - trigger: time
    at:
      entity_id: sensor.familie_laatst_opgehaald
      offset: "48:00:00"
actions:
  - action: persistent_notification.create
    data:
      title: "Agenda-feed"
      message: "Al twee dagen heeft geen agenda-app de feed opgehaald."
```

## Bekende beperkingen

- **Alleen-lezen:** wijzigingen in je agenda-app gaan niet terug naar Home Assistant.
- **Beperkte periode:** een feed gaat maximaal 365 dagen terug en 365 dagen vooruit.
- **Geen herinneringen of gasten:** die staan niet in de feed. Stel herinneringen in je agenda-app in.
- **Kleuren:** de kleuren van je kalenders zie je in Apple Agenda. Andere apps kunnen ze negeren.
- **Kalenders die niet reageren** ontbreken in de feed tot ze weer werken.

## De integratie verwijderen

1. Open onder **Instellingen → Apparaten & diensten → iCal feed** het menu (⋮) van elke feed en kies **Verwijderen**. Daarmee verdwijnt ook de sensor van de feed.
2. Nadat je de laatste feed hebt verwijderd, vraagt Home Assistant of je de integratie wilt verwijderen. Bevestig dat. Je kunt het ook later doen: open onder **Instellingen → Marketplace** **iCal feed**, kies het menu (⋮) en verwijder de integratie.
3. Vraagt een reparatie onder **Instellingen → Systeem → Reparaties** om een herstart? Herstart dan Home Assistant om af te ronden.
4. Zeg het abonnement op de link op in je agenda-apps. Een verwijderde feed antwoordt met `410`, dus apps die de link nog gebruiken tonen een fout.

Je kalenders in Home Assistant blijven zoals ze zijn.

## Werkt iets niet?

- **Open de link in een browser.** `404` betekent een verkeerde link, `410` dat de link is vervangen of de feed verwijderd, `503` dat de feed is uitgeschakeld of niet kon laden.
- **Ontbreekt een kalender?** Home Assistant toont een reparatie onder **Instellingen → Systeem → Reparaties**.
- **Kom je er niet uit?** Download de diagnostiek van de feed en [meld een probleem](https://github.com/sir-Unknown/ha_ical_feed/issues).

</details>
