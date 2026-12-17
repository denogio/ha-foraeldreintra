# ForældreIntra til Home Assistant

[![HACS](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz)
[![CI](https://github.com/denogio/ha-foraeldreintra/actions/workflows/ci.yml/badge.svg)](https://github.com/denogio/ha-foraeldreintra/actions/workflows/ci.yml)

Lektier, ugeplaner, skoleskema, beskeder, skolekalender og månedsplaner fra ForældreIntra (SkoleIntra) direkte i Home Assistant. Med et familiekort, der viser hele familiens næste skoledag på ét sted.

*[English version below](#english)*

![Familiekortet i lyst tema](https://raw.githubusercontent.com/denogio/ha-foraeldreintra/main/docs/images/family-light.png)

## Indhold

- [Det får du](#det-får-du)
- [Installation](#installation)
- [Opsætning](#opsætning)
- [Entiteter](#entiteter)
- [Kort](#kort)
- [Dashboards](#dashboards)
- [Tjenester](#tjenester)
- [Hændelser og automatiseringer](#hændelser-og-automatiseringer)
- [Månedsplaner som PDF](#månedsplaner-som-pdf)
- [AI til ugeplanen](#ai-til-ugeplanen)
- [Privatliv](#privatliv)
- [Fejlsøgning](#fejlsøgning)
- [Udvikling](#udvikling)
- [Licens](#licens)

## Det får du

- **Lektier** pr. barn og samlet, som du kan markere som lavet direkte fra dashboardet.
- **Lektier og husk fra ugeplanen.** Lærerens fritekst bliver til konkrete opgaver med dato, fx "Husk idrætstøj" eller "Læs til torsdag".
- **Skoleskema** som kalender og sensor, med vikarer og fraværende lærere markeret. Skemaet hentes fra SkoleIntras skemamodul og virker også, når ugeplanen ikke er udgivet.
- **Ugeplan** samlet og opdelt i generelt, fokus og skema.
- **Beskeder** med antal ulæste og seneste emne. Åbn en besked i beskedkortet for at læse hele tråden og hente bilag, **svar** på den eller **skriv en ny besked** til skolen. Integrationen ændrer kun noget hos skolen, når du selv sender en besked eller trykker **Markér som læst**.
- **Skolekalender** med ture, arrangementer og ferier.
- **Månedsplaner** fra SFO, klub og café, læst direkte fra PDF-bilag i beskederne og vist som kalender.
- **Hændelser**, når der kommer nye lektier, beskeder, månedsplaner eller arrangementer, så du kan lave notifikationer.
- **Familiekort og lektiekort**, der indlæses automatisk. Du skal ikke tilføje ressourcer selv.
- **En enhed pr. barn** og danske og engelske navne på alle entiteter.
- **Log ind igen fra brugerfladen**, hvis skolen afviser adgangskoden.
- **Diagnostik**, hvor login og børnenes navne er fjernet.

Integrationen bygger på Python-biblioteket [`foraeldreintra`](https://github.com/denogio/foraeldreintra), som også kan bruges uden Home Assistant.

## Installation

### HACS (anbefalet)

1. Åbn **HACS** og vælg **⋮ → Brugerdefinerede repositories**.
2. Tilføj `https://github.com/denogio/ha-foraeldreintra` som typen **Integration**.
3. Installér **ForældreIntra** og genstart Home Assistant.

### Manuelt

Kopiér mappen `custom_components/foraeldreintra` til `config/custom_components/` og genstart Home Assistant.

Integrationen er testet mod Home Assistant 2026.10 og nyere.

## Opsætning

1. Gå til **Indstillinger → Enheder og tjenester → Tilføj integration** og vælg **ForældreIntra**.
2. Indtast skolens adresse, fx `https://dinskole.m.skoleintra.dk/`, og dit forældrelogin til SkoleIntra.

   Brug det almindelige brugernavn og den adgangskode, du logger ind med på skolens ForældreIntra. UNI-Login og MitID understøttes ikke.
3. Vælg bagefter under **Konfigurér**, hvilke børn og hvilke dele der skal vises.

### Indstillinger

| Indstilling | Standard | Beskrivelse |
| --- | --- | --- |
| Børn | alle | Hvilke børn der får entiteter. |
| Vis lektie-sensorer | til | En lektiesensor pr. barn og en samlet. |
| Vis skoleskema som kalender / sensor | til | Skoleskemaet som kalender og som sensor. |
| Vis samlet ugeplan-sensor | til | Ugeplanen i én sensor med markdown. |
| Separate sensorer for generelt, fokus og skema | fra | Ugeplanens dele hver for sig. |
| Vis lektier og husk fra ugeplanen | til | Opgaver udtrukket af ugeplanens tekst. |
| Tilføj lektier fra ugeplanen til lektielisten | fra | Lægger ugeplanens lektier ind i lektiesensoren. Ekstra nøgleord kan angives, fx `diktatord, øveord`. |
| AI til ugeplan | fra | Se [AI til ugeplanen](#ai-til-ugeplanen). |
| Vis beskeder / skolekalender / månedsplaner | til | Hentes hver 3. time og fejler uafhængigt af hinanden. |
| Fag-oversættelser | tom | Én pr. linje, fx `HDS=Håndværk og Design`. |
| Lærernavne | tom | Én pr. linje, fx `ABC=Anna Andersen`. |
| Skjul fag pr. barn | tom | JSON, fx `{"Anna": ["MELBAND"]}`. Fjerner fagene fra skemaet. |

Lektier, ugeplan og skema hentes hver time. Beskeder, skolekalender og månedsplaner hentes hver 3. time.

## Entiteter

Entitets-id'erne bygger på barnets navn og på Home Assistants sprog, da entiteten blev oprettet. Eksemplerne bruger det opdigtede barn Anna Bøgh og dansk. På engelsk hedder de fx `_messages`, `_monthly_plan`, `_school_calendar`, `_weekly_plan_tasks` og `event.foraeldreintra_new_item`. Kortene finder selv entiteterne, uanset hvad de hedder.

| Entitet | Eksempel | Tilstand og vigtige attributter |
| --- | --- | --- |
| Lektier (alle) | `sensor.foraeldreintra_lektier_alle` | Antal lektier. `items` med `barn`, `dato`, `fag`, `tekst`, `links`, `homework_id`, `completed`. |
| Lektier | `sensor.foraeldreintra_anna_bogh_lektier` | Som ovenfor for ét barn, plus `barn` og `klasse`. |
| Ugeplan-opgaver | `sensor.foraeldreintra_anna_bogh_ugeplan_opgaver` | Antal. `homework`, `reminders`, `tasks`. |
| Ugeplan | `sensor.foraeldreintra_anna_bogh_ugeplan` | Ugenummer. `days`, `items`, `markdown`, `class_or_group`. |
| Ugeplan generelt / fokus / skema | `sensor.foraeldreintra_anna_bogh_ugeplan_generelt` | Valgfrie, slået fra som standard. |
| Skoleskema | `sensor.foraeldreintra_anna_bogh_skoleskema` | Ugenummer. `days` og `lessons` med fag, lærer, lokale og vikar. |
| Skoleskema | `calendar.foraeldreintra_anna_bogh_skoleskema` | Én begivenhed pr. lektion. |
| Beskeder | `sensor.foraeldreintra_anna_bogh_beskeder` | Antal ulæste. `conversations` (med `thread_id` og `thread_path`), `seneste_emne`, `seneste_afsender`. |
| Skolekalender | `calendar.foraeldreintra_anna_bogh_skolekalender` | Skolens arrangementer, ture og ferier. |
| Månedsplan | `sensor.foraeldreintra_anna_bogh_manedsplan` | Dagens aktivitet. `i_dag`, `i_morgen`, `upcoming`, `pdfs`. |
| Månedsplan | `calendar.foraeldreintra_anna_bogh_manedsplan` | Én begivenhed pr. aktivitet i månedsplanen. |
| Nyt | `event.foraeldreintra_nyt` | Se [Hændelser](#hændelser-og-automatiseringer). |

## Kort

Kortene indlæses automatisk, når integrationen er sat op. Du skal ikke tilføje noget under **Betjeningspaneler → Ressourcer**. Har du en gammel ressource liggende fra en tidligere version, gør den ingen skade, men du kan fjerne den.

### Familiekort

Viser den næste skoledag for alle børn: lektier, husk, aktiviteter, vikarer, mødetid og fritid. Ved siden af står de kommende dage. Nederst vises knapper til månedsplanerne og, hvis du slår det til, ulæste beskeder for administratorer. Før kl. 12 på en skoledag vises dagen i dag, ellers den næste skoledag.

```yaml
type: custom:foraeldreintra-family-card
```

| Mulighed | Standard | Beskrivelse |
| --- | --- | --- |
| `title` | ingen | Overskrift over datoen. |
| `children` | alle | Liste med fornavne, fx `[Anna, Lars]`. |
| `days_ahead` | `4` | Antal kommende skoledage, 0 til 10. `0` skjuler kolonnen. |
| `show_messages` | `false` | Vis ulæste beskeder. Vises kun for administratorer. |
| `show_monthly_plan` | `true` | Vis knapper til månedsplanernes PDF'er. |
| `show_calendar` | `true` | Vis arrangementer fra skolekalenderen. |
| `compact` | `false` | Tættere layout. |
| `focus_switch_hour` | `12` | Klokkeslæt, hvor kortet skifter fra i dag til næste skoledag. |

<p>
  <img src="https://raw.githubusercontent.com/denogio/ha-foraeldreintra/main/docs/images/family-dark.png" alt="Familiekortet i mørkt tema" width="64%">
  <img src="https://raw.githubusercontent.com/denogio/ha-foraeldreintra/main/docs/images/family-mobile-light.png" alt="Familiekortet på en telefon" width="30%">
</p>

### Lektiekort

En lektieliste med visuel editor, filtre og knapper til at markere lektier som lavet.

```yaml
type: custom:foraeldreintra-homework-card
entity: sensor.foraeldreintra_lektier_alle
title: Lektier
```

Alle muligheder kan sættes i kortets editor. De vigtigste er `display_period`, `group_by_child`, `compact`, `hide_completed`, `child_filter`, `subject_filter`, `child_aliases`, `subject_aliases`, `show_derived_items` og `status_indicator_style` (`dot`, `bar` eller `none`).

![Lektiekortet](https://raw.githubusercontent.com/denogio/ha-foraeldreintra/main/docs/images/homework-light.png)

### Beskedkort

Skolens beskeder til alle børn i én liste, nyeste først. Tryk på en besked for at læse hele tråden og åbne bilag. En besked, der er sendt til flere af børnene, vises kun én gang med hvert barns forbogstav. Øverst vælger du **Alle børn** eller et eller flere børn ud fra deres forbogstav, og **Alle** og **Ulæste** skifter mellem alle beskeder og kun de ulæste. Valget af børn huskes på den enhed, du bruger. Ulæst betyder ulæst på ForældreIntra: beskeden markeres ikke som læst på skolens side, når du åbner den her. Det gør først knappen **Markér som læst** i den åbne besked, og bagefter kan du markere den som ulæst igen. En besked til flere af børnene markeres for dem alle.

**Svar og skriv til skolen.** **Svar** i en åben besked skriver til afsenderen af den seneste besked, du har fået i tråden, ligesom Svar på ForældreIntra. Dit svar kommer over skolens citat af tråden. En besked til flere af børnene får ét svar, sendt fra det første barns indbakke. **Ny besked** øverst på kortet: vælg barn, en eller flere modtagere blandt barnets lærere og skolens ledelse, et emne på højst 50 tegn og selve beskeden. Før beskeden sendes, spørger kortet, om den skal sendes til de valgte modtagere fra barnets indbakke. Beskeder sendes én gang og prøves aldrig igen af sig selv. Fejler det, så tjek **Sendte beskeder** på ForældreIntra, før du prøver igen, for skolen kan have modtaget den. Bilag kan ikke sendes. Bemærk, at ForældreIntra selv markerer tråden som læst, når et svar skrives.

<img src="https://raw.githubusercontent.com/denogio/ha-foraeldreintra/main/docs/images/messages-reply-light.png" alt="Beskedkortet med et svar under en åben tråd" width="49%"> <img src="https://raw.githubusercontent.com/denogio/ha-foraeldreintra/main/docs/images/messages-new-dark.png" alt="En ny besked til to modtagere i mørkt tema" width="49%">

**Beskeder kan være følsomme.** Kortet viser dem kun for Home Assistant-administratorer, og tråde, bilag og `get_message` afviser andre brugere. Læg kortet på et dashboard med **Kun administrator** slået til, se [`beskeder.yaml`](docs/dashboards/beskeder.yaml), og ikke på en fælles vægskærm. Beskedsensorens antal og seneste emne kan alle brugere med adgang til Home Assistant stadig læse, for Home Assistant har ikke rettigheder pr. entitet.

```yaml
type: custom:foraeldreintra-messages-card
# valgfrit: title, children: [Anna], limit: 10, unread_only: true (start på Ulæste),
# entities: [sensor.foraeldreintra_anna_bogh_beskeder]
```

<img src="https://raw.githubusercontent.com/denogio/ha-foraeldreintra/main/docs/images/messages-light.png" alt="Beskedkortet med en åben tråd og et PDF-bilag" width="60%">

## Dashboards

Tre færdige dashboards ligger i [`docs/dashboards`](docs/dashboards). Indsæt dem under **Indstillinger → Betjeningspaneler → Tilføj betjeningspanel → Nyt betjeningspanel fra bunden → ⋮ → Rå konfigurationseditor**.

- [`vaegskaerm.yaml`](docs/dashboards/vaegskaerm.yaml): familiekortet alene over hele skærmen. Til en tablet i køkkenet eller ved hoveddøren.
- [`skole.yaml`](docs/dashboards/skole.yaml): familiekortet øverst og derunder ét barns lektier, skema og ugeplan, plus skolekalender og månedsplan. Ret entitets-id'erne til dine egne børn, og kopiér barnets sektion én gang pr. barn.
- [`beskeder.yaml`](docs/dashboards/beskeder.yaml): beskedkortet med alle og ulæste beskeder. Opret det med **Kun administrator** slået til.

## Tjenester

| Tjeneste | Felter | Beskrivelse |
| --- | --- | --- |
| `foraeldreintra.mark_homework_done` | `homework_id`, valgfrit `config_entry_id` | Markér en lektie som lavet. |
| `foraeldreintra.mark_homework_undone` | `homework_id`, valgfrit `config_entry_id` | Fjern markeringen igen. |
| `foraeldreintra.get_message` | `thread_id`, valgfrit `config_entry_id` | Returnerer hele beskedtråden med tekst, afsender, tidspunkt og bilag. Kun tråde fra beskedsensoren kan hentes, og kun administratorer må kalde den. |
| `foraeldreintra.mark_message_read` | `thread_id`, valgfrit `read` (standard `true`) og `config_entry_id` | Markerer tråden som læst på ForældreIntra, eller som ulæst med `read: false`, for hvert barn der har den. Kun for administratorer. |
| `foraeldreintra.get_message_recipients` | `child` (navn, fornavn eller id), valgfrit `config_entry_id` | Returnerer dem, barnet kan skrive til: `recipients` med `id`, `name` og `group` (`Staff` eller `SchoolManagement`). Kun for administratorer. |
| `foraeldreintra.reply_message` | `thread_id`, `text`, valgfrit `child` og `config_entry_id` | Svarer afsenderen af den seneste besked i tråden. Sendes én gang. Kun for administratorer. |
| `foraeldreintra.send_message` | `child`, `recipients` (id'er eller navne fra `get_message_recipients`), `subject` (højst 50 tegn), `text`, valgfrit `config_entry_id` | Sender en ny besked fra barnets indbakke. Sendes én gang. Kun for administratorer. |

Lektiemarkeringen gemmes kun i Home Assistant. Integrationen ændrer kun noget hos skolen via `mark_message_read`, `reply_message` og `send_message`. Fejler en afsendelse, får du fejlen "Beskeden blev ikke bekræftet sendt". Tjek så **Sendte beskeder** på ForældreIntra, før du prøver igen.

```yaml
action: foraeldreintra.send_message
data:
  child: Anna
  recipients: [Karen Klasselærer]
  subject: Fravær tirsdag
  text: |-
    Hej Karen

    Anna er hos tandlægen tirsdag fra kl. 10.
```

```yaml
action: foraeldreintra.mark_homework_done
data:
  homework_id: 8b8a3af869d24400
```

## Hændelser og automatiseringer

`event.foraeldreintra_nyt` udløses, når der dukker noget nyt op. Samme indhold sendes også som hændelsen `foraeldreintra_new_item` på Home Assistants event-bus. Første gang et område hentes, fx ved en ny installation eller når du slår beskeder til, registreres alt eksisterende stille, så du ikke får en bunke notifikationer for gammelt indhold.

| `event_type` | Vigtige felter |
| --- | --- |
| `new_homework` | `barn`, `dato`, `fag`, `tekst`, `homework_id` |
| `new_weekplan_task` | `barn`, `kind`, `dato`, `fag`, `tekst` |
| `new_message` | `barn`, `emne`, `afsender`, `dato`, `uddrag`, `har_bilag`, `thread_id`, `thread_path` |
| `new_monthly_plan` | `barn`, `kind`, `titel`, `maaned`, `aar`, `pdf_path` |
| `new_school_event` | `barn`, `titel`, `start`, `slut`, `hele_dagen` |

```yaml
triggers:
  - trigger: state
    entity_id: event.foraeldreintra_nyt
conditions:
  - condition: template
    value_template: "{{ trigger.to_state.attributes.event_type == 'new_message' }}"
actions:
  - action: notify.mobile_app_telefon
    data:
      title: "Ny besked til {{ trigger.to_state.attributes.barn }}"
      message: "{{ trigger.to_state.attributes.emne }}"
```

## Månedsplaner som PDF

Månedsplanerne fra SFO, klub og café sendes typisk som PDF-bilag til en besked. Integrationen finder dem, læser aktiviteterne ud til kalenderen og sensoren og gør selve PDF'en tilgængelig bag Home Assistants login:

```text
GET /api/foraeldreintra/{entry_id}/pdf/{nøgle}
```

Stien står i attributten `pdfs` på månedsplan-sensoren. Familiekortet henter den med dit Home Assistant-login og åbner den i en ny fane. Filerne ligger kun i hukommelsen og bliver aldrig lagt i `www`.

Beskedtråde og deres bilag hentes på samme måde, når du åbner dem:

```text
GET /api/foraeldreintra/{entry_id}/messages/{barn_id}/{tråd_id}
GET /api/foraeldreintra/{entry_id}/attachment/{nøgle}
```

Den første sti står som `thread_path` i beskedsensorens `conversations`. Kun tråde fra listen kan hentes, og kun PDF, billeder og ren tekst vises direkte i browseren. Andre bilag hentes som filer.

## AI til ugeplanen

Ugeplanens fritekst fortolkes som standard med faste regler. Hvis du har en AI Task-entitet, fx Google Generative AI eller OpenAI, kan du vælge den under indstillingerne:

- **Fra**: kun regler.
- **Som reserve**: AI bruges, når reglerne ikke finder noget.
- **Altid**: AI læser hele ugeplanen.

Ugeplanens tekst sendes til den AI-tjeneste, du vælger. Lad indstillingen stå på **Fra**, hvis du ikke ønsker det.

## Privatliv

- Brugernavn og adgangskode gemmes i Home Assistant og sendes kun til skolens SkoleIntra-adresse.
- Integrationen læser kun hos skolen, med tre undtagelser, som kun sker, når en administrator selv beder om det: markér en besked som læst eller ulæst, svar på en besked og send en ny besked. Alt går gennem biblioteket `foraeldreintra`.
- Diagnostik fra integrationen fjerner login og erstatter børnenes navne med `child_1`, `child_2` og så videre.

## Fejlsøgning

- **Login fejler.** Tjek skolens adresse, og at du kan logge ind med samme brugernavn i en browser. Afviser skolen den gemte adgangskode, viser Home Assistant **Log ind igen** ved integrationen under **Enheder og tjenester**.
- **Et område mangler**, fx beskeder. Skolen kan have slået modulet fra. Det påvirker ikke resten af integrationen.
- **Kortet dukker ikke op.** Genindlæs browseren helt. Kortene hentes med integrationens version i adressen, så en opdatering henter automatisk den nye udgave.
- **Fejl i loggen om layout.** SkoleIntra har ændret en side. Opret en issue, og vedhæft gerne diagnostik.

Slå fejlsøgningslog til med:

```yaml
logger:
  logs:
    custom_components.foraeldreintra: debug
    foraeldreintra: debug
```

## Udvikling

Testene kører mod en rigtig Home Assistant via `pytest-homeassistant-custom-component`:

```bash
pip install -r requirements-test.txt home-assistant-frontend
pytest -q tests/
```

`home-assistant-frontend` skal matche den Home Assistant-version, som `pytest-homeassistant-custom-component` installerer. CI finder versionen automatisk.

Screenshots laves ud fra en opdigtet demoskole, se [`tools/screenshots/README.md`](tools/screenshots/README.md).

## Licens

MIT. Projektet startede som en videreudvikling af [CagosDk/ha-foraeldreintra](https://github.com/CagosDk/ha-foraeldreintra). Ikoner fra [Lucide](https://lucide.dev) (ISC).

Projektet er ikke tilknyttet eller godkendt af Skoleintra eller Itslearning.

---

<a id="english"></a>

# ForældreIntra for Home Assistant (English)

Homework, weekly plans, timetable, messages, school calendar and monthly plans from the Danish school platform ForældreIntra (SkoleIntra), straight into Home Assistant. Includes a family card that shows the whole family's next school day in one place.

All entity names are translated to English. The cards themselves are in Danish, as is the school data.

## Features

- **Homework** per child and combined, with a done/undone toggle on the dashboard.
- **Homework and reminders from the weekly plan.** The teacher's free text becomes dated tasks, such as "bring PE clothes" or "read by Thursday".
- **Timetable** as a calendar and a sensor, with substitute and absent teachers marked. It comes from SkoleIntra's timetable module, so it works even when no weekly plan is published.
- **Weekly plan**, combined and split into general, focus and schedule.
- **Messages** with the unread count and latest subject. Read whole threads in the messages card, **reply**, or **write a new message** to the school. The integration only changes anything at the school when you send a message or press **Markér som læst** (mark as read) yourself.
- **School calendar** with trips, events and holidays.
- **Monthly plans** from after-school care, clubs and cafés, parsed from PDF attachments and shown as a calendar.
- **Events** for new homework, messages, monthly plans and school events, for notifications.
- **Family card and homework card**, loaded automatically. No resources to add by hand.
- **One device per child**, with Danish and English entity names.
- **Re-authentication from the UI** when the school rejects the stored password.

Built on the [`foraeldreintra`](https://github.com/denogio/foraeldreintra) Python library, which also works without Home Assistant.

## Installation

**HACS (recommended):** open HACS, choose **⋮ → Custom repositories**, add `https://github.com/denogio/ha-foraeldreintra` as an **Integration**, install **ForældreIntra** and restart Home Assistant.

**Manual:** copy `custom_components/foraeldreintra` into `config/custom_components/` and restart.

Tested against Home Assistant 2026.10 and later.

## Setup

1. Go to **Settings → Devices & services → Add integration** and pick **ForældreIntra**.
2. Enter the school URL, such as `https://yourschool.m.skoleintra.dk/`, and your parent login for SkoleIntra. This is the plain username and password for the school's ForældreIntra. UNI-Login and MitID are not supported.
3. Use **Configure** to choose children and features. The options match the Danish table above:
   - children
   - homework sensors
   - timetable calendar and sensor
   - weekly plan sensors
   - weekly plan tasks
   - homework derived from the weekly plan
   - AI mode
   - messages, school calendar and monthly plans
   - subject and teacher aliases
   - hidden subjects per child

Homework, weekly plans and the timetable refresh hourly. Messages, the school calendar and monthly plans refresh every 3 hours, and each of them fails independently.

## Entities

Entity IDs are built from the child's name and from Home Assistant's language when the entity was created. With Danish: `sensor.foraeldreintra_<child>_lektier`, `_ugeplan_opgaver`, `_ugeplan`, `_skoleskema`, `_beskeder` and `_manedsplan`; `calendar.foraeldreintra_<child>_skoleskema`, `_skolekalender` and `_manedsplan`; plus `sensor.foraeldreintra_lektier_alle` and `event.foraeldreintra_nyt`. With English the suffixes are `_messages`, `_monthly_plan`, `_school_calendar`, `_weekly_plan_tasks` and `event.foraeldreintra_new_item`. The cards find the entities either way. See the Danish table for attributes.

## Cards

All cards load automatically once the integration is set up.

```yaml
type: custom:foraeldreintra-family-card
# optional: title, children: [Anna], days_ahead: 4, show_messages, show_monthly_plan,
# show_calendar, compact, focus_switch_hour: 12
```

```yaml
type: custom:foraeldreintra-homework-card
entity: sensor.foraeldreintra_lektier_alle
```

The homework card has a visual editor for all its options.

```yaml
type: custom:foraeldreintra-messages-card
# optional: title, children: [Anna], limit: 10, unread_only: true (start on Ulæste), entities: [...]
```

The messages card lists the school's messages for all children, newest first. Tap one to read the whole thread and open attachments. A message sent to several of your children appears once. At the top you choose **Alle børn** (all children) or one or more children by their initial, and **Alle** and **Ulæste** switch between all messages and only the unread ones. The choice of children is remembered on the device you use. Unread means unread at ForældreIntra: nothing is marked as read at the school when you open it here. The **Markér som læst** button in the open message does that, and you can mark it as unread again afterwards. A message sent to several of your children is marked for all of them.

**Replying and writing.** **Svar** (reply) in an open message writes to the sender of the latest message you received in the thread, like Svar at ForældreIntra, with your text above the school's quote. A message to several children gets one reply, sent from the first child's inbox. **Ny besked** (new message) at the top: pick a child, one or more recipients among the child's teachers and the school management, a subject of at most 50 characters, and the text. The card asks for confirmation, naming the recipients and the child's inbox, before it sends. A message is sent once and never retried automatically. If sending fails, check **Sendte beskeder** (sent messages) at ForældreIntra before trying again, since the school may have received it. Attachments can't be sent. Note that ForældreIntra itself marks the thread as read when a reply is written.

**Messages can be sensitive.** The card shows them to Home Assistant administrators only, and threads, attachments and `get_message` refuse other users. Put the card on a dashboard with **Admin only** turned on (see `beskeder.yaml`), not on a shared wall screen. The family card's `show_messages` is off by default and is also admin only. Any Home Assistant user can still read the messages sensor's count and latest subject, since Home Assistant has no per entity permissions.

## Dashboards

Three ready-made dashboards live in [`docs/dashboards`](docs/dashboards): `vaegskaerm.yaml`, the family card alone on a wall tablet; `skole.yaml`, a full sections dashboard with one section per child; and `beskeder.yaml`, the messages card for an admin only dashboard. Paste them into a new dashboard's raw configuration editor and change the entity IDs to your own children.

## Services

- `foraeldreintra.mark_homework_done` and `foraeldreintra.mark_homework_undone` take `homework_id` and an optional `config_entry_id`.
- `foraeldreintra.get_message` takes `thread_id` (from the messages sensor's `conversations`) and returns the whole thread with text, sender, time and attachments. Administrators only.
- `foraeldreintra.mark_message_read` takes `thread_id` and optionally `read` (default `true`) and marks the thread as read at ForældreIntra, or as unread with `read: false`, for every child that has it. Administrators only.
- `foraeldreintra.get_message_recipients` takes `child` (name, first name or id) and returns `recipients` with `id`, `name` and `group` (`Staff` or `SchoolManagement`). Administrators only.
- `foraeldreintra.reply_message` takes `thread_id`, `text` and optionally `child`, and replies to the sender of the latest message in the thread. Sent once. Administrators only.
- `foraeldreintra.send_message` takes `child`, `recipients` (ids or names from `get_message_recipients`), `subject` (at most 50 characters) and `text`, and sends a new message from the child's inbox. Sent once. Administrators only.
- The homework done state is stored only in Home Assistant. The integration only changes anything at the school through `mark_message_read`, `reply_message` and `send_message`. If sending fails, the error says the message was not confirmed sent: check **Sendte beskeder** at ForældreIntra before trying again.

## Events

`event.foraeldreintra_nyt` fires `new_homework`, `new_weekplan_task`, `new_message`, `new_monthly_plan` and `new_school_event`. The same payload goes out as the `foraeldreintra_new_item` bus event. The first time an area is fetched, everything already there is recorded silently, so old content doesn't flood your notifications.

## Monthly plan PDFs

PDF attachments are served behind Home Assistant authentication at `/api/foraeldreintra/{entry_id}/pdf/{key}`. Message threads are at `/api/foraeldreintra/{entry_id}/messages/{child_id}/{thread_id}` (the `thread_path` of each conversation) and their attachments at `/api/foraeldreintra/{entry_id}/attachment/{key}`. The path is in the monthly plan sensor's `pdfs` attribute. Files are kept in memory only and never written to `www`.

## AI for the weekly plan

The weekly plan is parsed with rules by default. You can pick an AI Task entity and use it as a fallback or always. The weekly plan text is then sent to that AI service.

## Privacy

- Credentials are stored in Home Assistant and only sent to the school's SkoleIntra address.
- The integration only reads from the school, with three exceptions that happen only when an administrator asks for them: marking a message read or unread, replying, and sending a new message. All of it goes through the `foraeldreintra` library.
- Diagnostics redact credentials and replace the children's names with `child_1`, `child_2` and so on.

## Development

```bash
pip install -r requirements-test.txt home-assistant-frontend
pytest -q tests/
```

The `home-assistant-frontend` version must match the Home Assistant version that `pytest-homeassistant-custom-component` installs.

Screenshots are rendered from an invented demo school, see [`tools/screenshots/README.md`](tools/screenshots/README.md).

## License

MIT. This project started from [CagosDk/ha-foraeldreintra](https://github.com/CagosDk/ha-foraeldreintra). Icons by [Lucide](https://lucide.dev) (ISC). Not affiliated with or endorsed by Skoleintra or Itslearning.
