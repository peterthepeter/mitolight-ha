# MITO LIGHT ML4 · Diagnose 0.1.0

Inoffizielle, experimentelle Home-Assistant-Integration für ein Mitohacker 4.0 mit Bluetooth LE. Die Taste **Werte auslesen** erstellt eine Momentaufnahme. Die Integration überwacht keine laufende Sitzung und ersetzt keinen Abschalttimer.

## Installation und Einrichtung

Voraussetzungen sind Home Assistant ab 2026.12.4, der sechsstellige ML4-Anmeldecode und ein Bluetooth-Adapter oder ESPHome-Proxy mit aktiven BLE-Verbindungen. Die Integration gehört nicht zum Hersteller MITO LIGHT.

Öffne **Einstellungen → Marketplace → Über Link hinzufügen** und gib `https://github.com/peterthepeter/mitolight-ha` ein. Wähle bei Bedarf **Integration**, öffne **MITO LIGHT ML4** und wähle **Installieren**. Bei HACS findest du die Funktion unter **HACS → ⋮ → Benutzerdefinierte Repositories**. Füge dort dieselbe URL mit dem Typ **Integration** hinzu und lade die Integration herunter.

1. In Home Assistant unter **Einstellungen → System → Neustart** Home Assistant neu starten.
2. Panel am Hauptschalter einschalten, Bluetooth aktivieren und die MITO LIGHT App schließen. Eine Sitzung muss dafür nicht laufen.
3. **Einstellungen → Geräte & Dienste** öffnen und das entdeckte ML4 bestätigen. Alternativ über **Integration hinzufügen → MITO LIGHT ML4** das Panel anhand seiner Bluetooth-Adresse auswählen. Im nächsten Schritt den ML4-Anmeldecode eingeben. Home Assistant speichert ihn lokal im Integrationseintrag. Den Code nicht in Fehlerberichten teilen.
4. Die Geräteseite öffnen und **Werte auslesen** drücken. Bis zu 50 Sekunden warten. Bei **Vollständig** die angezeigten Werte mit dem Panel vergleichen.

## Was passiert beim Ausschalten?

**Bluetooth sichtbar** verwendet die Empfangsmeldungen von Home Assistant. Die Anzeige kann nach dem Ausschalten verzögert umspringen. Reichweite und eine aktive App-Verbindung können sie ebenfalls beeinflussen. Sie zeigt weder den Netzschalter noch eine aktive Sitzung sicher an.

Die fünf Messwerte (Sitzungsstatus, Dauer, Restzeit, Rotlicht und Nahinfrarot) bleiben als letzte Momentaufnahme stehen. **Letzte Abfrage** und **Diagnoseergebnis** zeigen deren Kontext. Ein neuer Versuch verwirft die vorherigen Werte. Fehlende Messwerte bleiben unbekannt. Nach einem Neustart von Home Assistant beginnt die Anzeige ohne Messwerte.

Beim Wiedereinschalten bleibt die Zuordnung zur Bluetooth-Adresse erhalten. Sobald das Panel wieder sichtbar ist, die Taste erneut drücken. Es gibt keine automatische Verbindung, keine Start- oder Stoppbefehle und keine Änderung von Uhr, Timer oder Licht. Pro Abfrage nutzt die Integration kurz einen aktiven BLE-Verbindungsplatz.

## Fehlersuche

- **Panel nicht sichtbar** oder **Verbindungsfehler** — Panel, App-Verbindung, Proxy-Reichweite und freie aktive Verbindungsplätze prüfen.
- **Keine Anmeldeantwort** — die App schließen, warten und erneut abfragen. Die Integration sendet die konfigurierte ML4-Anmeldung einmal pro Tastendruck.
- **Unvollständig** — nur die empfangenen Werte werden angezeigt. Das Attribut `invalid_frames` zählt verworfene fehlerhafte Pakete. Bleibt die erste Kanalantwort aus, entfällt die zweite Abfrage, um die Kanäle nicht zu verwechseln.

## Protokoll und Tests

Die Diagnose nutzt FFF0, abonniert FFF1 und schreibt Anfragen mit Bestätigung an FFF2. Die einzigen Nachrichten sind Anmeldung, Gerätestatus und zwei Kanalabfragen. ML4 liefert in der getesteten Firmware pro Kanal drei Nutzbytes ohne Kanalnummer. Die Zuordnung folgt der Reihenfolge der Anfragen. Die alternative Vierbyteantwort mit Kanalnummer wird ebenfalls unterstützt.

Direkt am Mac wurden Status, Dauer, Restzeit und beide Helligkeiten gelesen. Beide Kanäle hatten denselben Wert. Zur unabhängigen Prüfung der Zuordnung am Panel zwei unterschiedliche Werte einstellen und erneut abfragen. Der reale ESPHome-Transport steht noch aus.

Für die Entwicklung Python 3.14 mit den Paketen in `requirements-test.txt` verwenden. Im Projektverzeichnis ausführen:

```sh
python -m unittest discover -s tests
python smoke.py
```

Der zweite Test lädt die Integration lokal in Home Assistant Core mit simuliertem Bluetooth, prüft neun Entitäten, Verlust und Rückkehr des Funksignals und entlädt die Integration. Beide Tests arbeiten ohne echtes Panel.
