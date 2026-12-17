# Ændringslog

Alle væsentlige ændringer i ForældreIntra til Home Assistant. *[English below](#changelog-english).*

## 3.4.1

### Rettet

Beskedkortet er gennemgået for tilgængelighed (kort 1.4.1):

- Fokusringen, links og fejltekster tager stadig farve fra dit tema, men blandes mod tekstfarven, så de er tydelige nok i både lyst og mørkt tema. Med Home Assistants standardfarver var de for svage på et lyst kort.
- Felterne, du bekræfter, før en ny besked sendes, står nu i almindelig tekstfarve. Knappen **Ulæste** og krydset på en modtager er også gjort tydeligere.
- Fejler et svar, flyttes fokus til svarteksten og ikke til **Send svar**, så ét tryk på Enter ikke sender igen, før du har tjekket **Sendte beskeder**.
- Skærmlæsere får besked om, at et svar eller en ny besked er sendt, og om hvilke felter der mangler.
- Krydset på en modtager har et større trykfelt, og mens du bekræfter, ser modtagerne låste ud.

## 3.4.0

### Nyt

- **Svar** i en åben besked på beskedkortet. Svaret går til afsenderen af den seneste besked, du har fået i tråden, ligesom Svar på ForældreIntra, og kommer over skolens citat. Tråden hentes igen bagefter, så dit svar står i den.
- **Ny besked** øverst på beskedkortet: vælg barn, modtagere blandt barnets lærere og skolens ledelse, emne (højst 50 tegn) og tekst. Kortet spørger, før beskeden sendes, og nævner modtagerne og barnets indbakke.
- **Tjenesterne `foraeldreintra.get_message_recipients`, `foraeldreintra.reply_message` og `foraeldreintra.send_message`.** Kun for administratorer.
- Beskeder sendes én gang og prøves aldrig igen af sig selv. Fejler det, siger fejlen, at beskeden ikke blev bekræftet sendt, og at du skal tjekke **Sendte beskeder** på ForældreIntra, før du prøver igen.

### Ændret

- Kræver biblioteket `foraeldreintra` 0.3.0, som kan svare og sende beskeder.
- README's afsnit om privatliv er rettet: integrationen ændrer noget hos skolen, men kun når en administrator selv markerer eller sender en besked.

## 3.3.0

### Nyt

- **Markér som læst** i en åben besked på beskedkortet. Beskeden markeres som læst på ForældreIntra, og antallet af ulæste falder med det samme. Bagefter kan den markeres som ulæst igen. En besked, der er sendt til flere af børnene, markeres for dem alle. Det er det eneste, integrationen ændrer hos skolen, og det sker kun, når du trykker på knappen.
- **Tjenesten `foraeldreintra.mark_message_read`** med `thread_id` og valgfrit `read: false` for at markere som ulæst. Kun for administratorer.
- **Vælg børn** øverst på beskedkortet: **Alle børn** eller et eller flere børn ud fra deres forbogstav. Valget huskes på den enhed, du bruger, og antallet af ulæste følger de valgte børn.

### Ændret

- Kræver biblioteket `foraeldreintra` 0.2.0, som kan markere beskeder som læst.

## 3.2.3

### Rettet

- **En besked kan åbnes igen** på beskedkortet. Før skete der intet, når man åbnede en besked, man lige havde lukket.
- **Antallet af ulæste på beskedkortet** tæller nu alle beskeder, også dem længere nede end kortets `limit`. Det passer derfor med beskedsensorerne.

### Nyt

- **Alle og Ulæste** øverst på beskedkortet. Ulæste viser kun de ulæste beskeder, også gamle, med en kort forklaring: ulæst betyder ulæst på ForældreIntra, og at åbne en besked i Home Assistant ændrer det ikke. `unread_only: true` starter kortet på Ulæste.
- **[`beskeder.yaml`](docs/dashboards/beskeder.yaml)** har ikke længere overskriften "Ulæste skolebeskeder" med et tal pr. barn uden navn. Kortet viser selv antallet.

## 3.2.2

### Rettet

- **Gamle månedsplaner vises ikke længere.** Kun planer for denne måned og frem kommer med. Før blev den nyeste plan vist, når der ikke var en aktuel, også selvom den var fra foråret.

## 3.2.1

### Rettet

- **Månedsplanerne på familiekortet kan åbnes igen**, også i Home Assistant-appen og i kioskvisning. Knapperne er nu almindelige links med en kortlivet, signeret adresse fra Home Assistant, så PDF'en åbner uden at appen skal sende login med. Før skete der intet ved et tryk i appen.
- **Bilag på beskedkortet** åbner på samme måde.

## 3.2.0

### Ændret

- **Beskeder er kun for administratorer.** Beskeder fra skolen kan være følsomme, så beskedkortet, tråde, bilag og tjenesten `get_message` afviser nu brugere, der ikke er administratorer i Home Assistant.
- **Familiekortets `show_messages` er slået fra som standard**, fordi kortet ofte hænger på en fælles skærm. Slår du det til, ser kun administratorer beskederne.
- **Nyt eksempel** [`beskeder.yaml`](docs/dashboards/beskeder.yaml) til et dashboard med **Kun administrator**. Beskederne er taget ud af `skole.yaml`.

## 3.1.1

### Rettet

- **Beskedkortet** sorterer nu efter den dato, skolen viser, ligesom skolens egen liste. Før kunne en ældre tråd med et nyt svar ligge øverst med en ældre dato.

## 3.1.0

### Nyt

- **Beskedkort** (`custom:foraeldreintra-messages-card`): alle børnenes beskeder i én liste. Tryk på en besked for at læse hele tråden og åbne bilag. En besked til flere af børnene vises én gang.
- **Tjenesten `foraeldreintra.get_message`** returnerer en hel beskedtråd med tekst, afsender, tidspunkt og bilag, til automatiseringer og scripts.
- **Beskedtråde og bilag** hentes bag Home Assistants login på `/api/foraeldreintra/{entry_id}/messages/…` og `/attachment/…`. Kun PDF, billeder og ren tekst vises direkte i browseren.
- **`thread_id` og `thread_path`** på hver samtale i beskedsensoren og i hændelsen `new_message`.

Beskeder markeres stadig aldrig som læst på skolens side.

## 3.0.0

En ny major-version, der bygger på Python-biblioteket [`foraeldreintra`](https://github.com/denogio/foraeldreintra).

### Nyt

- **Familiekort** (`custom:foraeldreintra-family-card`) med næste skoledag for alle børn, kommende dage, ulæste beskeder og månedsplaner.
- **Kortene indlæses automatisk.** Du skal ikke længere tilføje ressourcer under Betjeningspaneler.
- **Beskeder** pr. barn med antal ulæste. Integrationen læser kun og markerer aldrig noget som læst.
- **Skolekalender** pr. barn med ture, arrangementer og ferier.
- **Månedsplaner** fra SFO, klub og café, læst ud af PDF-bilag. De vises som sensor og kalender, og selve PDF'en kan hentes bag Home Assistants login.
- **Lektier og husk fra ugeplanen** som egen sensor, med datoer ud fra formuleringer som "til torsdag" og "inden fredag".
- **AI til ugeplanen** (valgfrit) via en AI Task-entitet, som reserve eller altid.
- **Hændelsesentiteten** `event.foraeldreintra_nyt` og bus-hændelsen `foraeldreintra_new_item` for nye lektier, opgaver, beskeder, månedsplaner og arrangementer.
- **En enhed pr. barn** og entitetsnavne på dansk og engelsk.
- **Log ind igen** fra brugerfladen, når skolen afviser adgangskoden.
- **Diagnostik**, hvor login og børnenes navne er fjernet.
- **Lektiesensoren** har fået attributterne `barn` og `klasse`.
- **Nyt ikon.**

### Ændret

- **Entiteternes viste navne** kommer nu fra enheden, fx "Anna Bøgh Lektier" i stedet for "ForældreIntra lektier (Anna Bøgh)". Entitets-id'er og unikke id'er er uændrede, så dashboards og automatiseringer virker som før.
- **Hentning:** lektier, ugeplan og skema hentes hver time. Beskeder, skolekalender og månedsplaner hentes hver 3. time, og hvert område kan fejle uden at påvirke de andre.
- **Fejl i ét område**, fx en side SkoleIntra har ændret, logges som en advarsel for netop det område. Et modul, skolen har slået fra, adskilles fra en tom side.
- **Lektie-id'er** beregnes som før, så markeringer af lavede lektier bevares.

### Rettet

- **Børn, der fravælges** i indstillingerne, fjernes korrekt, også når ét barns navn er begyndelsen af et andets.
- **Familiekortet** viser skoletiden, også når det kun viser ét barn.

## 2.5.3 og tidligere

Se [udgivelserne på GitHub](https://github.com/denogio/ha-foraeldreintra/releases).

---

<a id="changelog-english"></a>

# Changelog (English)

## 3.4.1

### Fixed

The messages card had an accessibility review (card 1.4.1):

- The focus ring, links and error text still take their colour from your theme, but are mixed toward the text colour so they are clear enough in light and dark themes. With Home Assistant's default colours they were too faint on a light card.
- The fields you confirm before a new message is sent now use the normal text colour. The **Ulæste** button and the remove cross on a recipient are clearer too.
- When a reply fails, focus moves to the reply text rather than **Send svar**, so one Enter does not send again before you have checked **Sendte beskeder**.
- Screen readers announce that a reply or a new message was sent, and which fields are missing.
- The remove cross on a recipient has a larger touch area, and recipients look locked while you confirm.

## 3.4.0

### New

- **Svar** (reply) in an open message on the messages card. The reply goes to the sender of the latest message you received in the thread, like Svar at ForældreIntra, above the school's quote. The thread is fetched again afterwards, so your reply shows in it.
- **Ny besked** (new message) at the top of the messages card: pick a child, recipients among the child's teachers and the school management, a subject (at most 50 characters) and the text. The card asks before sending, naming the recipients and the child's inbox.
- **The services `foraeldreintra.get_message_recipients`, `foraeldreintra.reply_message` and `foraeldreintra.send_message`.** Administrators only.
- Messages are sent once and never retried automatically. If sending fails, the error says the message was not confirmed sent and to check **Sendte beskeder** at ForældreIntra before trying again.

### Changed

- Requires the `foraeldreintra` library 0.3.0, which can reply and send messages.
- The README's privacy section is corrected: the integration changes things at the school, but only when an administrator marks or sends a message.

## 3.3.0

### New

- **Markér som læst** (mark as read) in an open message on the messages card. The message is marked as read at ForældreIntra and the unread count drops at once. It can be marked as unread again afterwards. A message sent to several of your children is marked for all of them. This is the only thing the integration changes at the school, and only when you press the button.
- **The `foraeldreintra.mark_message_read` service** with `thread_id` and an optional `read: false` to mark as unread. Administrators only.
- **Choose children** at the top of the messages card: **Alle børn** (all children) or one or more children by their initial. The choice is remembered on the device you use, and the unread count follows the chosen children.

### Changed

- Requires the `foraeldreintra` library 0.2.0, which can mark messages as read.

## 3.2.3

### Fixed

- **A message opens again** on the messages card. Before, nothing happened when you opened a message you had just closed.
- **The unread count on the messages card** now counts every message, also those below the card's `limit`, so it matches the messages sensors.

### New

- **All and Unread** at the top of the messages card (Danish labels "Alle" and "Ulæste"). Unread shows only the unread messages, old ones included, with a short note: unread means unread at ForældreIntra, and opening a message in Home Assistant does not change that. `unread_only: true` starts the card on Unread.
- **[`beskeder.yaml`](docs/dashboards/beskeder.yaml)** no longer has the "Ulæste skolebeskeder" heading with an unnamed count per child. The card shows the count itself.

## 3.2.2

### Fixed

- **Old monthly plans are no longer shown.** Only plans for this month and later are included. Before, the newest plan was shown when there was no current one, even if it was from last spring.

## 3.2.1

### Fixed

- **Monthly plans on the family card open again**, also in the Home Assistant companion app and in kiosk mode. The buttons are now plain links with a short lived, signed address from Home Assistant, so the PDF opens without the app having to send a login. Before, a tap in the app did nothing.
- **Attachments on the messages card** open the same way.

## 3.2.0

### Changed

- **Messages are admin only.** School messages can be sensitive, so the messages card, threads, attachments and the `get_message` service now refuse users who are not Home Assistant administrators.
- **The family card's `show_messages` is off by default**, since the card often hangs on a shared screen. When turned on, only administrators see the messages.
- **New example** [`beskeder.yaml`](docs/dashboards/beskeder.yaml) for an admin only dashboard. Messages were taken out of `skole.yaml`.

## 3.1.1

### Fixed

- **The messages card** now sorts by the date the school shows, like the school's own list. An older thread with a new reply could appear on top with an older date.

## 3.1.0

### Added

- **Messages card** (`custom:foraeldreintra-messages-card`): every child's messages in one list. Tap a message to read the whole thread and open attachments. A message sent to several children appears once.
- **`foraeldreintra.get_message` service** returns a whole thread with text, sender, time and attachments, for automations and scripts.
- **Message threads and attachments** are served behind Home Assistant authentication at `/api/foraeldreintra/{entry_id}/messages/…` and `/attachment/…`. Only PDFs, images and plain text open inline.
- **`thread_id` and `thread_path`** on every conversation in the messages sensor and in the `new_message` event.

Messages are still never marked as read at the school.

## 3.0.0

A new major version built on the [`foraeldreintra`](https://github.com/denogio/foraeldreintra) Python library.

### Added

- **Family card** (`custom:foraeldreintra-family-card`): the next school day for every child, the days ahead, unread messages and monthly plans.
- **Cards load automatically.** No dashboard resources to add.
- **Messages** per child with the unread count. Read-only, so nothing is ever marked as read.
- **School calendar** per child.
- **Monthly plans** from after-school care, clubs and cafés, parsed from PDF attachments. They come as a sensor and a calendar, with the PDF served behind Home Assistant authentication.
- **Weekly plan tasks:** homework and reminders from the weekly plan, dated from phrases such as "til torsdag".
- **Optional AI** for the weekly plan through an AI Task entity.
- **`event.foraeldreintra_nyt`** and the `foraeldreintra_new_item` bus event for new items.
- **One device per child**, with Danish and English entity names.
- **Re-authentication** from the UI.
- **Diagnostics** with credentials and children's names redacted.
- **`barn` and `klasse`** attributes on the homework sensor.
- **A new icon.**

### Changed

- **Friendly names** now come from the device. Entity IDs and unique IDs are unchanged.
- **Polling:** homework, weekly plans and the timetable refresh hourly. Messages, the school calendar and monthly plans refresh every 3 hours, each failing independently.
- **A failing area**, such as a page SkoleIntra has changed, logs a warning for that area only. A module the school has switched off is told apart from an empty page.
- **Homework IDs** are computed as before, so done markings survive the upgrade.

### Fixed

- **Removing an unselected child** no longer touches another child whose name starts the same way.
- **The family card** shows school hours when it shows a single child.
