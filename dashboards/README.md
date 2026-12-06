# Betjeningspanelet Fyr

Se om fyret kører, om der er en alarm, og hvor tæt kedlen ligger på den ønskede temperatur. På den brede skærm står forbrænding og pilleforbrug ved siden af hinanden. På mobilen kommer driftsstatus og temperatur først. Tryk på en måling for at se dens detaljer i Home Assistant.

![Fyr-dashboard med drift, temperaturer, forbrænding, træpiller og historik](../docs/images/fyr-overblik.jpg)

**[Hent fyr.yaml](https://raw.githubusercontent.com/JRJenZens/StokerCloud4HA/main/dashboards/fyr.yaml)** · [Se filen på GitHub](fyr.yaml)

## Installation

1. Konfigurér **StokerCloud4HA** og kontrollér, at dit fyr har entiteter i Home Assistant. Dashboardet kan bruges med læseadgang.
2. Installér **Button Card** via Marketplace eller HACS, hvis du mangler det. **Card Mod** er valgfrit og giver følerlisten og grafen samme kant som resten af dashboardet. [Button Card](https://github.com/custom-cards/button-card) · [Card Mod](https://github.com/thomasloven/lovelace-card-mod)
3. Åbn `fyr.yaml` i en teksteditor. Erstat alle forekomster af **12345** med dit serienummer, og ret modellinjen **NBE · BLACKSTAR 16 kW** til dit fyr.
4. Tjek listen øverst i filen mod **Indstillinger → Enheder og tjenester → StokerCloud4HA → din enhed**. Klik på en entitet og åbn tandhjulet for at se dens entitets-id. Ældre installationer, engelske navne og omdøbte entiteter kan have andre id’er. Ret id’et efter `&navn` på den relevante linje.
5. Opret et tomt dashboard under **Indstillinger → Betjeningspaneler**, og åbn det fra sidepanelet. Vælg **Redigér betjeningspanel → ⋮ → Tekstbaseret redigering**. Indsæt hele den tilpassede fil, vælg **Gem** og derefter **Færdig**. Bruger du et eksisterende dashboard, erstatter dette dets visninger.

Hvis røgføleren midlertidigt mangler en gyldig måling, står **Røgtemperatur** fortsat i følerlisten. Grafen viser faktisk og ønsket kedeltemperatur over seks timer. På en ny installation fyldes grafen, efterhånden som Home Assistant registrerer målinger.

## På mobilen

<img src="../docs/images/fyr-mobil.jpg" width="320" alt="Fyr-dashboard ved 390 pixels bredde med driftsstatus øverst, derefter forbrænding og træpiller">

## Træpiller

![Magasinindhold, døgnforbrug, sneglens ydelse og samlet forbrug](../docs/images/fyr-traepiller.jpg)
