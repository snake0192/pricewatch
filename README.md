# PriceWatch – GitHub Edition
Preisüberwachung für Umbrel und Portainer. Garmin vívoactive 6 ist vorausgefüllt. Produktlinks und Versandkosten manuell hinzufügen; keine automatische Händlersuche. Preise werden nur aus eindeutigen verfügbaren EUR-Angeboten in JSON-LD gelesen. robots.txt, Weiterleitungen oder Shopschutz können Abfragen verhindern.

## Veröffentlichung
Alle Dateien aus dem ZIP auf oberster Ebene in snake0192/pricewatch hochladen. Die Datei `.github/workflows/docker.yml` muss exakt an diesem Pfad liegen; falls der Browser versteckte Ordner nicht übernimmt, über Add file > Create new file mit diesem Pfad erstellen und Inhalt einfügen. Unter Actions den Build kontrollieren. Nach erfolgreichem Build auf dem GitHub-Profil unter Packages das Paket pricewatch öffnen und in Package settings die Sichtbarkeit auf Public ändern, falls es privat ist. Öffentliche Pakete sind ohne Registry-Anmeldung abrufbar.

## Installation
Portainer > Stacks > Add stack > Name pricewatch > Web editor. Inhalt von compose.yaml einfügen und Deploy the stack. http://umbrel.local:13365 oder Server-IP verwenden. Nur vertrauenswürdiges lokales Netzwerk; kein Login, keine öffentliche Freigabe. Daten liegen im benannten Volume prices. Bei Updates Stack erneut bereitstellen und Image neu herunterladen; Volume nicht löschen. Vor Updates Daten sichern. Bei bereits vorhandener Installation Volume-Namen prüfen, um Daten zu übernehmen.

## Tests
`python -m unittest -v test_app` nach Installation von requirements.txt. CI führt diese Tests vor dem Image-Build aus. Live-Shop-Abfragen sind nicht garantiert.
