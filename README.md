# MITO LIGHT ML4 · Steuerung 0.3.1

Inoffizielle, experimentelle Home-Assistant-Integration für ein Mitohacker 4.0 mit Bluetooth LE. Home Assistant aktualisiert die Werte selbstständig. Die Taste **Werte auslesen** fordert zusätzlich eine sofortige Messung an. Die Integration ersetzt keinen Abschalttimer.

## Installation und Einrichtung

Voraussetzungen sind Home Assistant ab 2026.12.4, der sechsstellige ML4-Anmeldecode und ein Bluetooth-Adapter oder ESPHome-Proxy mit aktiven BLE-Verbindungen. Die Integration gehört nicht zum Hersteller MITO LIGHT.

Öffne **Einstellungen → Marketplace → Über Link hinzufügen** und gib `https://github.com/peterthepeter/mitolight-ha` ein. Wähle bei Bedarf **Integration**, öffne **MITO LIGHT ML4** und wähle **Installieren**. Bei HACS findest du die Funktion unter **HACS → ⋮ → Benutzerdefinierte Repositories**. Füge dort dieselbe URL mit dem Typ **Integration** hinzu und lade die Integration herunter.

1. In Home Assistant unter **Einstellungen → System → Neustart** Home Assistant neu starten.
2. Panel am Hauptschalter einschalten, Bluetooth aktivieren und die MITO LIGHT App schließen. Eine Sitzung muss dafür nicht laufen.
3. **Einstellungen → Geräte & Dienste** öffnen und das entdeckte ML4 bestätigen. Alternativ über **Integration hinzufügen → MITO LIGHT ML4** das Panel anhand seiner Bluetooth-Adresse auswählen. Im nächsten Schritt den ML4-Anmeldecode eingeben. Home Assistant speichert ihn lokal im Integrationseintrag. Den Code nicht in Fehlerberichten teilen.
4. Die Geräteseite öffnen und **Werte auslesen** drücken. Bis zu 50 Sekunden warten. Bei **Vollständig** die angezeigten Werte mit dem Panel vergleichen.

## Countdown und Umdreherinnerung

Nach dem Update bleiben vorhandene Geräte und Entitäten erhalten. Öffne **Einstellungen → Geräte & Dienste → MITO LIGHT ML4 → Gerät** und wähle unter **Umdreherinnerung** einen Modus.

| Modus | Verhalten bei sechs Minuten |
| --- | --- |
| Automatisch (Standard) | Die Erinnerung wird nach drei Minuten fällig. |
| Manuell | **Umdrehen nach** auf 2 Minuten stellen. Nach zwei Minuten bleiben vier Minuten für die zweite Seite. |
| Aus | Der Countdown läuft ohne Erinnerung. |

Der manuelle Regler unterstützt 0,5 bis 19,5 Minuten in 30-Sekunden-Schritten. Der Anfangswert ist 2 Minuten. Ist der Zeitpunkt gleich der Sitzungsdauer oder länger, entfällt die Erinnerung. Home Assistant speichert Modus und Zeitpunkt pro Gerät. Sie verändern keine Einstellung am Panel.

Die Sensoren **Restzeit**, **Zeit bis zum Umdrehen** und **Fortschritt** werden während der Sitzung lokal sekündlich berechnet. **Voraussichtliches Ende** zeigt die geschätzte Uhrzeit. Ohne laufende Sitzung zeigt die Restzeit nach einer erfolgreichen Abfrage 0 Sekunden. Die eingestellte Dauer bleibt separat sichtbar.

Bei einem Start über Home Assistant beginnt der Countdown mit der Bestätigung des Panels. Bei sichtbarem Panel prüft die Integration im Standby alle 30 Sekunden, während der Sitzung alle 15 Sekunden und zum erwarteten Ende. Die Zeitberechnung berücksichtigt die bereits verstrichene Zeit. Änderungen und Stopps direkt am Gerät werden erst bei einer Abfrage erkannt. Ein verpasster Umdrehzeitpunkt wird höchstens 35 Sekunden verspätet gemeldet.

### Signal per Automation

**Umdrehen fällig** wechselt beim gewählten Zeitpunkt von **Aus** auf **Ein** und bleibt bis zum Sitzungsende oder Abschalten der Erinnerung aktiv. Die Integration merkt sich das erwartete Ende einer bereits gemeldeten Sitzung, um nach einer erneuten Verbindung doppelte Signale zu vermeiden.

Für eine Ansage unter **Einstellungen → Automationen & Szenen → Automation erstellen → Neue Automation** den Auslöser **Entität → Zustand** wählen. Als Entität **Umdrehen fällig**, als Ausgangszustand **Aus** und als Zielzustand **Ein** auswählen. Unter **Aktion hinzufügen** die gewünschte Benachrichtigung wählen und die Automation speichern. Die Integration selbst spielt keinen Ton ab und unterbricht das Licht nicht.

## Steuerung am Gerät

Die Schreibbefehle sind experimentell und wurden bisher nur mit simuliertem Panel geprüft. Beim ersten Test direkt am Panel bleiben und das Display nach jedem Schritt prüfen. Bei unbestätigtem Stopp direkt am Gerät ausschalten.

| Bedienelement | Funktion |
| --- | --- |
| Sitzung | Startet oder stoppt das Licht bei eingeschaltetem Hauptschalter. |
| Dauer einstellen | 1 bis 20 Minuten in ganzen Minuten, nur bei gestoppter Sitzung. |
| Rotlicht einstellen | Setzt den RED-Kanal von 0 bis 100 %. |
| Nahinfrarot einstellen | Setzt den NIR-Kanal von 0 bis 100 %. |

Die Bereiche sind für diese Version gewählt. Einstellungen werden einzeln übertragen und starten keine Sitzung. Nach jeder Änderung das Ergebnis abwarten. Die Integration prüft vor dem Start Timer, Restzeit und beide Kanäle. Für den Start müssen die Restzeit und mindestens ein Kanal größer als null sein. **Aus** sendet nach der Anmeldung den Stopp ohne vorherige Messung. Läuft noch eine Abfrage, wartet der Stopp auf die freie Verbindung.

Nach einer Änderung liest die Integration die Werte zurück. Sie wiederholt keinen Schaltbefehl automatisch. Eine fehlende Bestätigung bedeutet, dass die tatsächliche Wirkung am Gerät geprüft werden muss. Bei einer Änderung am Touchscreen kann **Werte auslesen** die nächste automatische Abfrage vorziehen.

## Was passiert beim Ausschalten?

**Bluetooth sichtbar** verwendet die Empfangsmeldungen von Home Assistant. Die Anzeige kann nach dem Ausschalten verzögert umspringen. Reichweite und eine aktive App-Verbindung können sie ebenfalls beeinflussen. Sie zeigt weder den Netzschalter noch eine aktive Sitzung sicher an.

Wenn Home Assistant den Verlust des Bluetooth-Signals meldet, enden Countdown und Abfragen. Fehlende Messwerte werden unbekannt. Die nächste Sichtung löst eine neue Abfrage aus. Beim Wiedereinschalten oder Neustart wird keine Sitzung gestartet. Jede Abfrage nutzt kurz einen aktiven BLE-Verbindungsplatz.

## Fehlersuche

- **Panel nicht sichtbar** oder **Verbindungsfehler** — Panel, App-Verbindung, Proxy-Reichweite und freie aktive Verbindungsplätze prüfen.
- **Keine Anmeldeantwort** — die App schließen, warten und erneut abfragen. Die Integration sendet die konfigurierte ML4-Anmeldung einmal pro Verbindung.
- **Unvollständig** — nur die empfangenen Werte werden angezeigt. Das Attribut `invalid_frames` zählt verworfene fehlerhafte Pakete. Bleibt die erste Kanalantwort aus, entfällt die zweite Abfrage, um die Kanäle nicht zu verwechseln.

## Protokoll und Tests

Die Diagnose nutzt FFF0, abonniert FFF1 und schreibt Anfragen mit Bestätigung an FFF2. Neben Anmeldung, Status und Kanalabfragen verwendet die Steuerung 0x20 für Start/Stopp, 0x31 für den Timer und 0x41 für die Helligkeit. ML4 liefert in der getesteten Firmware pro Kanal drei Nutzbytes ohne Kanalnummer. Die Zuordnung folgt der Reihenfolge der Anfragen. Die alternative Vierbyteantwort mit Kanalnummer wird ebenfalls unterstützt.

Direkt am Mac wurden Status, Dauer, Restzeit und beide Helligkeiten gelesen. Beide Kanäle hatten denselben Wert. Zur unabhängigen Prüfung der Zuordnung am Panel zwei unterschiedliche Werte einstellen und erneut abfragen. Das automatische Abfragen und die Erinnerung wurden mit simuliertem Bluetooth getestet.

Für die Entwicklung Python 3.14 mit den Paketen in `requirements-test.txt` verwenden. Im Projektverzeichnis ausführen:

```sh
python -m unittest discover -s tests
python smoke.py
```

Der zweite Test lädt die Integration lokal in Home Assistant Core mit simuliertem Bluetooth, prüft 19 Entitäten, den Erinnerungsmodus, Timer, Start und Stopp, Verlust und Rückkehr des Funksignals und entlädt die Integration. Beide Tests arbeiten ohne echtes Panel.

## Markenbilder

Ab 0.3.1 liefert die Integration das [App-Icon](https://apps.apple.com/de/app/mito-light/id6502370809) und den [MITO LIGHT-Schriftzug](https://cdn.myshoptet.com/usr/www.mitolight.cz/user/logos/mitolight_logo_1.svg) lokal in zwei Auflösungen aus. Für helle Hintergründe ist der weiße Schriftanteil dunkel gesetzt. Home Assistant bestimmt, wo das Symbol oder der Schriftzug erscheint.

Die Marken und Grafiken gehören ihren jeweiligen Rechteinhabern. Dieses Community-Projekt ist unabhängig von MITO LIGHT.
