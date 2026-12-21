![Clever + Home Assistant](banner.png)

# Clever-integration til Home Assistant

En uofficiel Home Assistant-integration til Clever-ladebokse. Projektet er ikke
leveret eller understøttet af Clever. Det læser ladeboksdata fra Clevers private,
udokumenterede mobil-API og live sessionsdata fra Firebase Firestore.

## Oprindelse og kreditering

Dette repo følger fork-kæden fra [ham-der-udvikleren/clever-home-assistant](https://github.com/ham-der-udvikleren/clever-home-assistant),
det oprindelige upstream-projekt af [@ham-der-udvikleren](https://github.com/ham-der-udvikleren),
via [thedigitaljedi86/clever-home-assistant](https://github.com/thedigitaljedi86/clever-home-assistant),
forken af [@thedigitaljedi86](https://github.com/thedigitaljedi86). Denne fork
vedligeholdes af [@GitrianDK](https://github.com/GitrianDK) og indeholder de lokale
read-only-, energi- og CI-ændringer beskrevet nedenfor.

## Funktioner

Integrationen er **read-only**: den viser ladeboks-, lade- og energidata, men kan ikke
starte eller stoppe opladning eller ændre Clevers indstillinger. Clever-login og
fornyelse af Firebase-token bruger POST; datahentning bruger GET. En lokal kontrol
afviser andre backend-kald. Se [READ_ONLY.md](READ_ONLY.md) for begrænsninger og
detaljer om energisummer.

Ladeboksoplysninger opdateres cirka hvert minut. Live ladestatus og sessioner hentes
cirka hvert 10. sekund. Entiteterne kræver ingen ekstra opsætning ud over din
Clever-konto.

## Entiteter

Hver ladeboks får egne statusentiteter. Live- og energientiteter vises for Clever-
kontoen og knyttes til en ladeboks, når live data identificerer den.

| Platform | Entiteter |
|---|---|
| Sensor | Status, Sidst set, Model, Faseantal, Ampere |
| Binary sensor | Online |
| Live sensor | Opladningsstatus, Leveret energi, Estimeret sluttidspunkt, Session startet, Statusbesked |
| Live binary sensor | Oplader, Stop anmodet |
| Energisensor | Energi i alt på kontoens egne ladebokse; Energi ladet ude på andre ladepunkter med samme Clever-konto |

Energientiteterne kan bruges i Home Assistants Energi-panel. Summerne gemmes ved
genstart og tæller sessioner, som fortsat findes i Clevers `active-transactions`
Firestore-samling. Clevers historik og opbevaringsperiode er ikke dokumenteret; data,
der fjernes fra samlingen, før integrationen når at hente dem, kan ikke genskabes.
Summerne er ikke afregningsdata.

## Installation med HACS

Repoet installeres som et brugerdefineret integrationsrepo i HACS:

1. Åbn HACS, klik på menuen med tre prikker, og vælg **Custom repositories**.
2. Tilføj `https://github.com/GitrianDK/clever-home-assistant` med typen **Integration**.
3. Hent Clever-integrationen, og genstart Home Assistant.
4. Gå til **Indstillinger → Enheder og tjenester → Tilføj integration**, søg efter
   **Clever**, og log ind med din Clever-konto.

Se HACS’ [vejledning til brugerdefinerede repositories](https://hacs.dev/docs/faq/custom_repositories/).

## Manuel installation

Kopiér `custom_components/clever` til `config/custom_components/clever`, genstart
Home Assistant, og tilføj derefter Clever under **Indstillinger → Enheder og
tjenester**.

## Vigtige begrænsninger

- API’et er privat og udokumenteret og kan ændres uden varsel.
- Read-only-kontrollen ligger i integrationen; Clever-kontoen bruger ikke en særskilt
  read-only-token. Beskyt Home Assistant-konfigurationen og dens sikkerhedskopier.
- Live sessioner er kun tilgængelige, mens Clever returnerer dem i Firestore-samlingen.
- Integrationens funktioner er kun afprøvet med en P40-ladeboks.

## Udvikling

GitHub Actions kører testsuiten med `pytest-homeassistant==2026.12.3` på Linux samt
HACS- og Hassfest-validering.
