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

## Set up

1. Add **iCal feed** under **Settings → Devices & services**.
2. Pick your calendars.
3. Copy the link from **Configure** and subscribe to it in your calendar app.

| When you add a feed | |
| --- | --- |
| Calendars | The calendars in the feed. |
| Link name | The end of the link, like `family.ics`. Fixed once the feed exists. |
| Days in the past / future | How far back and ahead the feed goes. Default: 7 and 30 days. |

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

## Good to know

- **Updates:** calendar apps decide how often they look. Google Calendar can take up to a day.
- **Colors:** the colors of your calendars show in Apple Calendar.
- **Last request sensor:** shows when a calendar app last fetched the feed. Handy for an alert when syncing stops.
- **Recurring events** appear as a series, like in the original calendar.
- **Read-only:** changes in your calendar app do not go back to Home Assistant.

## Something not working?

- **Open the link in a browser.** `404` means a wrong link, `410` means the link was replaced or the feed deleted.
- **A calendar is missing?** Home Assistant shows a repair under **Settings → System → Repairs**.
- **Still stuck?** Download the diagnostics of the feed and [open an issue](https://github.com/sir-Unknown/ha_ical_feed/issues).

<details>
<summary><strong>Nederlands</strong></summary>

## Wat je krijgt

- **Eén link, al je kalenders.** Combineer kalenders uit Home Assistant in één feed.
- **Altijd actueel.** Agenda-apps halen wijzigingen zelf op.
- **Privé als je wilt.** Deel alleen wanneer je bezet bent, zonder titels of plaatsen.
- **Veilige link.** Een lang geheim beschermt de feed; vervang het wanneer je wilt.

## Instellen

1. Voeg **iCal feed** toe onder **Instellingen → Apparaten & diensten**.
2. Kies je kalenders.
3. Kopieer de link onder **Configureren** en abonneer je erop in je agenda-app.

| Bij het toevoegen | |
| --- | --- |
| Kalenders | De kalenders in de feed. |
| Naam in de link | Het eind van de link, zoals `gezin.ics`. Ligt vast zodra de feed bestaat. |
| Dagen terug / vooruit | Hoe ver de feed terug en vooruit gaat. Standaard: 7 en 30 dagen. |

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

## Goed om te weten

- **Bijwerken:** agenda-apps bepalen zelf hoe vaak ze kijken. Bij Google Agenda kan dat een dag duren.
- **Kleuren:** de kleuren van je kalenders zie je in Apple Agenda.
- **Sensor Laatst opgehaald:** laat zien wanneer een agenda-app de feed voor het laatst ophaalde. Handig voor een melding als synchroniseren stopt.
- **Herhalende afspraken** verschijnen als reeks, net als in de oorspronkelijke kalender.
- **Alleen-lezen:** wijzigingen in je agenda-app gaan niet terug naar Home Assistant.

## Werkt iets niet?

- **Open de link in een browser.** `404` betekent een verkeerde link, `410` dat de link is vervangen of de feed verwijderd.
- **Ontbreekt een kalender?** Home Assistant toont een reparatie onder **Instellingen → Systeem → Reparaties**.
- **Kom je er niet uit?** Download de diagnostiek van de feed en [meld een probleem](https://github.com/sir-Unknown/ha_ical_feed/issues).

</details>
