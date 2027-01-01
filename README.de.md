<p align="center">
  <img src="custom_components/lotuslamp/brand/icon.png" alt="LotusLamp X" width="140">
</p>

# LotusLamp X – Home-Assistant-Integration

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![Validate](https://github.com/x1marc/homeassistant-lotuslamp/actions/workflows/validate.yml/badge.svg)](https://github.com/x1marc/homeassistant-lotuslamp/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**🇬🇧 [English instructions](README.md)**

<p align="center">
  <b>☕ Gefällt dir das Projekt? Spendier mir einen Kaffee!</b><br><br>
  <a href="https://buymeacoffee.com/x1marc"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" height="60"></a>
</p>

Steuert Bluetooth-Lampen und LED-Streifen der App **LotusLamp X** direkt aus Home Assistant. **Ohne App, ohne Cloud, ohne Konto.**

- 🔍 **Findet Lampen von selbst**, auch wenn nur ein Shelly sie empfängt
- 🌈 **Weiche Übergänge** beim Schalten, bei Helligkeit und Farbe, obwohl die Lampen selbst keine können
- 🔥 **19 zusätzliche Effekte** wie Kerze, Kaminfeuer, Polarlicht oder Sonnenaufgang, dazu die eingebauten Effekte der Lampe
- 🎚️ **Einstellbar**: Effektgeschwindigkeit, Übergangszeit und Farbreihenfolge
- 💬 **Klare Meldungen**, wenn eine Lampe nicht erreichbar ist, mit Angabe des Grundes

## Inhalt

- [Voraussetzungen](#voraussetzungen)
- [Unterstützte Lampen](#unterstützte-lampen)
- [Installation](#installation)
- [Einrichtung](#einrichtung)
- [Entitäten](#entitäten)
- [Effekte](#effekte)
- [Übergänge](#übergänge)
- [Beispiele](#beispiele)
- [Gut zu wissen](#gut-zu-wissen)
- [Hilfe bei Problemen](#hilfe-bei-problemen)
- [Fehler melden](#fehler-melden)

## Voraussetzungen

- Home Assistant **2026.3** oder neuer
- Ein Bluetooth-Empfänger in der Nähe der Lampe. Nicht jeder Empfänger kann alles:

| Empfänger | Findet die Lampe | Schaltet die Lampe |
|---|:---:|:---:|
| ESPHome-Bluetooth-Proxy mit `active: true` | ✅ | ✅ |
| Bluetooth-Adapter am Home-Assistant-Rechner | ✅ | ✅ |
| Shelly als Bluetooth-Proxy | ✅ | ❌ hört nur zu |

Du brauchst mindestens einen Empfänger, der auch schalten kann. Ist keiner in Reichweite, sagt dir die Integration das.

Der passende Teil einer ESPHome-Konfiguration:

```yaml
esp32_ble_tracker:

bluetooth_proxy:
  active: true
```

## Unterstützte Lampen

Die Integration erkennt eine Lampe an ihrem Bluetooth-Namen. Er muss mit einem dieser Texte beginnen:

`ELK-` · `ELK~` · `ELK#` · `MELK` · `ELBU-O` · `LED LIGHT STRIP` · `YD-BLEDW` · `HX6-BLEDWB`

Je nach Modell gibt es Farbe, Weiß, Farbtemperatur oder nur Helligkeit. Einige Namen passen zwar zur Liste, gehören aber zu Modellen, die die Integration nicht kennt; diese werden nicht angeboten.

**Mit echten Lampen getestet:** `ELK-BLEDOM`. Die anderen Modelle sind nach dem Verhalten der App umgesetzt, aber noch nicht ausprobiert. [Schreib mir](https://github.com/x1marc/homeassistant-lotuslamp/issues), ob deine funktioniert!

**Nicht möglich:** `ELK_BULB1`, `ELK_BULB2`, `ELK_BTCWCT…` und `ELK_TA`. Sie reagieren nur auf Bluetooth-Rundrufe, und die kann Home Assistant nicht senden.

## Installation

### Mit HACS (empfohlen)

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=x1marc&repository=homeassistant-lotuslamp&category=integration)

Oder von Hand:

1. In HACS **⋮ → Benutzerdefinierte Repositories** öffnen.
2. `https://github.com/x1marc/homeassistant-lotuslamp` eintragen, den Typ **Integration** wählen und hinzufügen.
3. Nach **LotusLamp X** suchen und herunterladen.
4. Home Assistant neu starten.

### Ohne HACS

Den Ordner `custom_components/lotuslamp` in den Ordner `custom_components` deiner Home-Assistant-Konfiguration kopieren und neu starten.

## Einrichtung

1. **Die App LotusLamp X schließen**, und zwar auf allen Handys. Eine Lampe nimmt nur eine Verbindung an.
2. **Einstellungen → Geräte & Dienste** öffnen. Gefundene Lampen stehen unter *Entdeckt*.
3. **Hinzufügen** anklicken und bestätigen.

Steht die Lampe nicht dort, wähle **Integration hinzufügen → LotusLamp X**. Dann siehst du alle Lampen in Reichweite.

Jede Lampe wird einzeln hinzugefügt. Die letzten Zeichen des Namens sind das Ende der Bluetooth-Adresse. So kannst du mehrere Lampen auseinanderhalten.

## Entitäten

| Entität | Was sie macht | Bereich | Standard |
|---|---|---|---|
| **Licht** | An/aus, Helligkeit und je nach Lampe Farbe, Weiß, Farbtemperatur und Effekte | | |
| **Effektgeschwindigkeit** | Tempo aller Effekte, auch während einer läuft | 0–100 % | 50 % |
| **Übergangszeit** | Dauer des Übergangs beim Schalten und beim Ändern von Helligkeit oder Farbe | 0–1 s in Schritten von 0,1 | 0,5 s |
| **Übergangsschritte pro Sekunde** | Wie fein ein Übergang unterteilt ist | 5–40 | 30 |
| **Farbreihenfolge** | Korrigiert Lampen, die Rot, Grün und Blau vertauschen. Die Lampe merkt sie sich. | RGB, RBG, GRB, GBR, BRG, BGR | |
| **Fehlermeldungen anzeigen** | Zeigt eine Meldung in Home Assistant, wenn die Lampe nicht erreichbar ist. Im Protokoll steht sie immer. | an/aus | aus |
| **Signalstärke** | Wie gut die Lampe empfangen wird, jede Minute aktualisiert. Das Attribut *Empfänger* nennt den Proxy oder Adapter. | dBm | |
| **Empfang** | Dasselbe in Worten, siehe unten | | |
| **Bluetooth-Empfänger** | Der Proxy oder Adapter, der mit der Lampe verbunden ist. Ohne Verbindung der mit dem besten Empfang. | | |
| **Verbindung** | Ob Home Assistant gerade mit der Lampe verbunden ist. 30 Sekunden nach dem letzten Befehl trennt es sich. | | |

Signalstärke und Empfang betrachten den besten Empfänger, der die Lampe auch **schalten** kann. Shellys zählen nicht.

| Empfang | Signalstärke | |
|---|---|---|
| Sehr gut | -65 dBm oder besser | |
| Gut | -66 bis -75 dBm | |
| Grenzwertig | -76 bis -79 dBm | Schalten kann ab und zu scheitern |
| Schwach | -80 dBm oder weniger | Verbindungen scheitern oft, Proxy näher stellen |
| Nicht erreichbar | | Kein Empfänger, der schalten kann, hört die Lampe |

Solange Home Assistant mit einer Lampe verbunden ist, sendet sie nichts, und der letzte Wert bleibt stehen.

Welche Entitäten es gibt, hängt von der Lampe ab. Eine rein weiße Lampe hat zum Beispiel keine Farbreihenfolge.

## Effekte

Effekte wählst du im Dialog des Lichts oder mit `effect` in einer Aktion. In Aktionen gilt der Name in `dieser Schrift`.

### Von Home Assistant gespielt

Diese gehen mit jeder Farblampe:

| Stimmung | Natur | Party und Anlässe |
|---|---|---|
| Atmen `breathing` ¹ | Polarlicht `aurora` | Party `party` |
| Herzschlag `heartbeat` ¹ | Ozean `ocean` | Weihnachten `christmas` |
| Kerze `candle` | Wald `forest` | Halloween `halloween` |
| Kaminfeuer `fireplace` | Lava `lava` | Polizei `police` |
| Romantik `romance` | Gewitter `thunderstorm` | Fernseher `television` |
| Pastellfarben `pastel` | Sonnenaufgang `sunrise` ² | Regenbogen `rainbow` |
| | Sonnenuntergang `sunset` ² | |

¹ nutzt die gewählte Farbe · ² läuft einmal, etwa 10 Minuten bei 50 % Tempo

Solange so ein Effekt läuft, bleibt die Bluetooth-Verbindung offen. Die App kann sich dann nicht verbinden, und ein Verbindungsplatz am Proxy ist belegt.

### In der Lampe eingebaut

Farbsprünge, Überblenden, Auf- und Abblenden einzelner Farben und Blitzlicht. Die Lampe spielt sie selbst, dafür ist keine offene Verbindung nötig. Welche es gibt, hängt vom Modell ab.

> ⚠️ Blitzlicht-Effekte, *Polizei* und *Gewitter* blitzen. Das kann für Menschen mit fotosensibler Epilepsie ein Problem sein.

## Übergänge

Die Lampen können nicht selbst überblenden. Die Integration sendet deshalb viele kleine Schritte schnell hintereinander.

- **Nicht weich genug?** Erhöhe die *Übergangsschritte pro Sekunde* bis auf 40 oder nimm eine längere Übergangszeit.
- **Die Lampe ruckelt oder hinkt hinterher?** Stell die Schritte auf 10 bis 20.
- **Es soll sofort wechseln?** Stell die Übergangszeit auf 0.

Eine Aktion kann ein eigenes `transition` mitgeben, das auch länger als 1 Sekunde sein darf.

`ELK-BLEDD…`-Lampen verschlucken schnelle Befehle. Sie bekommen immer weniger Schritte, egal was eingestellt ist.

## Beispiele

Die Entitätsnamen sind Beispiele, setz deine eigenen ein.

**In 5 Sekunden zu warmem Orange überblenden**

```yaml
action: light.turn_on
target:
  entity_id: light.wohnzimmer_lampe
data:
  rgb_color: [255, 120, 20]
  brightness_pct: 60
  transition: 5
```

**Kaminfeuer bei Sonnenuntergang**

```yaml
alias: Kaminfeuer am Abend
triggers:
  - trigger: sun
    event: sunset
actions:
  - action: light.turn_on
    target:
      entity_id: light.wohnzimmer_lampe
    data:
      effect: fireplace
```

**Lichtwecker an Werktagen**

```yaml
alias: Lichtwecker
triggers:
  - trigger: time
    at: "06:20:00"
conditions:
  - condition: time
    weekday: [mon, tue, wed, thu, fri]
actions:
  - action: light.turn_on
    target:
      entity_id: light.schlafzimmer_lampe
    data:
      effect: sunrise
```

**Effekt beenden**

```yaml
action: light.turn_on
target:
  entity_id: light.wohnzimmer_lampe
data:
  effect: "off"
```

## Gut zu wissen

- **Die Lampen melden ihren Zustand nicht.** Home Assistant zeigt, was es zuletzt gesendet hat. Änderungen per Fernbedienung oder App bemerkt es nicht.
- **30 Sekunden nach dem letzten Befehl wird die Verbindung getrennt**, damit du die App weiter nutzen kannst. Der erste Befehl danach dauert etwas länger. Von Home Assistant gespielte Effekte halten die Verbindung offen.
- **Nach dem Ausblenden behält die Lampe die kleinste Helligkeit.** Schaltest du sie danach mit Fernbedienung oder App ein, ist sie zuerst dunkel. Stört dich das, stell die Übergangszeit auf 0.
- **Mehrere Lampen:** Ein ESPHome-Proxy hält nur wenige Verbindungen gleichzeitig, normalerweise drei. Nimm bei vielen Lampen mehrere Proxys.

## Hilfe bei Problemen

Reagiert eine Lampe nicht, sieh zuerst unter **Einstellungen → System → Protokolle** nach: Dort steht der Grund. Mit *Fehlermeldungen anzeigen* beim Gerät siehst du ihn direkt im Dashboard. Ist der Schalter aus, laufen auch Automationen und Skripte nach einem fehlgeschlagenen Befehl weiter; ist er an, brechen sie dort ab.

| Problem | Was hilft |
|---|---|
| Die Lampe wird nicht gefunden | Stromversorgung prüfen, App auf allen Handys schließen, Empfänger näher an die Lampe stellen. |
| *„Nur Empfänger ohne Verbindungsfunktion … sehen die Lampe“* | Nur ein Shelly oder ein passiver Proxy ist in Reichweite. Stell einen ESPHome-Proxy mit `active: true` in die Nähe. |
| *„… der Empfang zu schwach ist“* | Proxy oder Adapter näher an die Lampe stellen oder einen zweiten Proxy nehmen. Gut sind -75 dBm oder besser (näher an 0). |
| *„Die Verbindung ist fehlgeschlagen“* | App schließen und noch einmal versuchen. Der Grund steht in Klammern, zum Beispiel dass alle Plätze am Proxy belegt sind. |
| Rot, Grün und Blau sind vertauscht | Die *Farbreihenfolge* ändern, bis die Farben stimmen. |
| Übergänge ruckeln | Siehe [Übergänge](#übergänge). |

## Fehler melden

Bitte [ein Issue öffnen](https://github.com/x1marc/homeassistant-lotuslamp/issues), auf Deutsch oder Englisch, und die Diagnosedaten anhängen: **Einstellungen → Geräte & Dienste → LotusLamp X → ⋮ → Diagnose herunterladen**. Sie zeigen das Modell, wer die Lampe wie gut empfängt und den zeitlichen Ablauf des letzten Übergangs. Die vollständige Bluetooth-Adresse steht nicht darin.

Für ein ausführliches Protokoll das hier in die `configuration.yaml` eintragen und neu starten:

```yaml
logger:
  logs:
    custom_components.lotuslamp: debug
```

## Hinweise

Dies ist ein privates Projekt. Es hat nichts mit den Herstellern der Lampen oder der App LotusLamp X zu tun. Danke an [elkbledom](https://github.com/dave-code-ruiz/elkbledom), das Lampen dieser Familie schon lange vorher in Home Assistant gesteuert hat.

## Lizenz

[MIT](LICENSE)
