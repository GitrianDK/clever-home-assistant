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

Integrationen starter som **read-only**. Den viser ladeboks-, lade- og energidata,
og opretter ingen styringsentiteter. Under integrationens indstillinger kan
opladningsstyring aktiveres særskilt. Kun da oprettes vælgeren til genaktivering af
intelligent opladning eller midlertidig deaktivering i 1 eller 3 timer. Alle øvrige
skrivekald afvises af API-klienten i begge tilstande. Se [READ_ONLY.md](READ_ONLY.md)
for begrænsninger og detaljer om energisummer.

Ladeboksoplysninger opdateres cirka hvert minut. Live ladestatus og sessioner hentes
cirka hvert 10. sekund. Entiteterne kræver ingen ekstra opsætning ud over din
Clever-konto.

## Entiteter

| Entitet | Beskrivelse |
|---|---|
| `sensor.status` | Ladeboksens driftsstatus |
| `sensor.last_seen` | Seneste kontakt fra ladeboksen |
| `sensor.model` | Ladeboksens model |
| `sensor.phase_count` | Antal faser |
| `sensor.ampere` | Ladeboksens strømstyrke |
| `binary_sensor.online` | Om ladeboksen er online |
| `sensor.live_charging_status` | Rå ladestatus for den aktuelle session |
| `sensor.live_energy_delivered` | Energi leveret i den aktuelle session |
| `sensor.live_estimated_finish_time` | Estimeret sluttidspunkt |
| `sensor.live_session_started_at` | Tidspunkt, hvor sessionen startede |
| `sensor.live_status_message` | Statusbeskeden fra Clever-appen |
| `binary_sensor.is_charging` | Om bilen lader lige nu |
| `binary_sensor.home_session` | Om den seneste Clever-session stadig er aktiv på en af kontoens egne ladebokse |
| `binary_sensor.live_stop_requested` | Om et stop er anmodet for den aktuelle session |
| `sensor.live_data_updated_at` | Tidspunktet for seneste vellykkede live-opdatering, til kontrol af dataenes friskhed |
| `sensor.energy_total` | Akkumuleret energi på kontoens egne ladebokse |
| `sensor.energy_away` | Akkumuleret energi på andre ladepunkter med samme Clever-konto |

Ved aktivt tilvalg af opladningsstyring tilføjes `select.smart_charging` med valgene
**Aktivér**, **Deaktivér i 1 time** og **Deaktivér i 3 timer**. Der findes ingen
funktion til at deaktivere intelligent opladning indtil bilen er fuldt opladet.

When the Home Assistant framework package is installed, an additional
`switch.automatic_charging` entity appears on the charger device. It only toggles
the package's `input_boolean.clever_automatic_charging_enabled`; it does not send a
command to Clever. The integration's **Charging control** option remains a separate
permission gate for commands from `select.smart_charging`.

Når du aktiverer opladningsstyring under Clever-integrationens indstillinger, skal
integrationen genindlæses, før vælgeren vises. Gå til **Indstillinger → Enheder og
tjenester → Integrationer → Clever**, åbn menuen **⋮**, og vælg **Genindlæs**.
Vælgeren vises derefter på ladeboksens enhedsside. Aktivering og genindlæsning
sender ingen styringskommando; en kommando sendes først, når du vælger en handling
i vælgeren.

Energientiteterne kan bruges i Home Assistants Energi-panel. Summerne gemmes ved
genstart og tæller sessioner, som fortsat findes i Clevers `active-transactions`
Firestore-samling. Clevers historik og opbevaringsperiode er ikke dokumenteret; data,
der fjernes fra samlingen, før integrationen når at hente dem, kan ikke genskabes.
Summerne er ikke afregningsdata.

## Installation med HACS

Repoet kan tilføjes i HACS som et brugerdefineret integrationsrepo:

1. Åbn HACS og vælg **Custom repositories** i menuen.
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
- Kontrollen ligger i integrationen; Clever-kontoen bruger ikke en særskilt
  read-only-token. Beskyt Home Assistant-konfigurationen og dens sikkerhedskopier.
- Live sessioner er kun tilgængelige, mens Clever returnerer dem i Firestore-samlingen.
- Integrationens funktioner er kun afprøvet med en P40-ladeboks.

## Udvikling

GitHub Actions kører testsuiten med `pytest-homeassistant==2026.12.3` på Linux samt
HACS- og Hassfest-validering.
