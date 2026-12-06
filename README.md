# StokerCloud4HA

Selvstændig Home Assistant-integration til NBE Blackstar via StokerClouds V2-grænseflade. Udviklet med V10.0527 som mål. Integrationsdomænet er `stokercloud4ha`, så den kan køre samtidig med NBE Stoker Cloud og StokerCloud Control.

## Installation med HACS

1. [Åbn StokerCloud4HA i HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=JRJenZens&repository=StokerCloud4HA&category=integration), og vælg **Download**. Du kan også tilføje `https://github.com/JRJenZens/StokerCloud4HA` som et brugerdefineret repository af typen **Integration**.
2. Genstart Home Assistant. Åbn **Indstillinger → Enheder og tjenester → Tilføj integration → StokerCloud4HA**.
3. Indtast fyrstyringens serienummer og dit StokerCloud-brugernavn. For gæsteadgang kan du lade adgangskoden være tom. Med et ejerlogin kan du indtaste adgangskoden og vælge **Aktivér betjening**. Du kan også gøre det senere via **Omkonfigurer**.
4. Vælg **Varmtvandsbeholder tilsluttet**, hvis fyrstyringen er koblet til en beholder. **Vis driftskode under Diagnostik** er valgfri. Begge valg kan ændres senere med tandhjulet på integrationssiden.
5. Åbn enheden **Blackstar <serienummer>**. Sammenhold **I drift**, **Røgtemperatur**, **Ønsket kedeltemperatur** og **Sneglens ydelse** med StokerCloud. Diagnosesensoren **StokerCloud-adgang** viser, hvad serveren meldte ved login.

Ved manuel installation henter du **Source code (zip)** fra [udgivelsen](https://github.com/JRJenZens/StokerCloud4HA/releases/latest). Kopiér mappen `custom_components/stokercloud4ha` til `/config/custom_components/stokercloud4ha` på Home Assistant, og fortsæt fra trin 2.

Dette er et uafhængigt projekt. Alle er velkomne til at hente, installere og bruge integrationen.

## Hvilke værdier vises?

Integrationen spørger samlet efter målingerne hvert 30. sekund. Den tilføjer en sensor første gang styringen leverer en gyldig værdi. Et midlertidigt manglende felt bliver utilgængeligt uden at de andre målinger forsvinder. Ved offlineanlæg eller forbindelsesfejl bliver de seneste værdier utilgængelige i Home Assistant.

- Kedlens temperatur og mål, røg-, skakt-, retur-, ekstern- og varmtvandstemperatur, ønsket varmtvandstemperatur og vandflow.
- Ydelse i kW og procent, faktisk og ønsket ilt, fotocelle, driftskode, drift og alarm.
- Rapporteret magasinindhold, sneglens ydelse i gram pr. seks minutter, styringens døgnforbrug, samlet pilleforbrug og forbrug pr. m².

Nye installationer opretter kun de to beholdersensorer, hvis varmtvandsbeholder er valgt. Ved opgradering beholder eksisterende installationer deres beholdersensorer, indtil valget ændres. Fravælger du dem senere, deaktiveres de med deres eksisterende entitets-id, så tilvalg kan gendanne dem. Driftskoden er skjult som standard. **I drift** og **Alarm** vises uafhængigt af disse valg.

Den ønskede kedeltemperatur læses fra det specifikt bestilte kedelfelt 2 eller styringens frontdata. Hvis begge mangler, er værdien ukendt. Et nul kan være en reel måling eller styringens visning for en umonteret føler. Du kan deaktivere de relevante entiteter på enhedssiden. Negativ magasinbeholdning gengives som rapporteret. Døgnforbruget er styringens egen tæller. Betydningen af perioden kan variere med firmware.

## Betjening

Ved aktivt tilvalg og bekræftet skriverettighed vises separate knapper til start og stop samt talfelter til kedeltemperatur og magasinindhold. **I drift** viser styringens `running`-signal. Før en skrivekommando kontrolleres serienummer og adgang igen. En positiv HTTP-status alene tæller ikke som kvittering. Home Assistant læser data igen efter en kvittering. Hvis et tal endnu ikke er afspejlet i aflæsningen, bliver det meldt til brugeren. Kommandoer gentages ikke automatisk efter timeout. Opstart og nedlukning kan tage tid.

### Afstil alarm

På fyrets enhedsside bliver **Afstil alarm** tilgængelig, når fyret melder en aktiv alarm og betjening med skriveadgang er slået til. Stå ved fyret og undersøg årsagen, som anvist af StokerCloud. Tryk én gang for at få bekræftelsesteksten. Tryk igen med samme Home Assistant-bruger efter mindst 2 sekunder og inden for 30 sekunder for at afstille alarmen.

Integrationen kontrollerer alarmen igen umiddelbart før afstilling. Efter kommandoen viser alarmsensoren styringens tilbagemelding. Ved eksempelvis en vedvarende følerfejl kan alarmen fortsat være aktiv.

## Login og fejlfinding

Login sker i din Home Assistant. Brugernavn og en eventuel adgangskode opbevares som almindelige Home Assistant-konfigurationsdata. Sessionstokenen holdes i hukommelsen. StokerClouds V2-login bruger HTTPS og loginparametre i URL-forespørgslen. Undgå HTTP-sporingslogning af disse kald. Integrationen logger ikke forespørgsler eller rå API-svar. En udløbet session fornys ved aflæsning. Nye tjenestevilkår skal håndteres hos StokerCloud.

Hvis en måling mangler, så hent **Download diagnostik** fra integrationen. Diagnostikken indeholder modtagne felt-id'er og målingstyper og udelader loginoplysninger, serienummer, måleværdier og rå svar.

## Udvikling

Fra projektets rod med Home Assistant Core installeret kan tests køres med `python -m unittest discover -s tests -v`. Integrationen er testet med en simuleret StokerCloud-server på Home Assistant Core 2025.10.0 og 2026.12.0. Aflæsning er desuden bekræftet på en fysisk V10.0527-styring. Alarmafstilling er afprøvet i simulation. Testene bruger lokale eksempeldata. Den integrerede test starter et isoleret Home Assistant-miljø med en simuleret StokerCloud-server og ændrer ikke et fysisk fyr.

- [V2-dataformat med eksempel](https://github.com/KristianOellegaard/stokercloud-client/wiki/Adding-additional-information)
- [NBE-feltnavne i PellMon](https://github.com/motoz/PellMon/blob/master/src/Pellmonsrv/plugins/nbecom/nbeprotocol/language/lang.uk.prop)
- [StokerCloud Write og de eksisterende V2-kommandoer](https://github.com/chaichuk/stokercloud_write)
- [Eksempel på V2-login med brugernavn og adgangskode](https://github.com/RolfStevns/stokercloud-ntfy)
