# OpenBalance Release Checklist

Dieser Leitfaden zeigt alle Schritte, um eine neue Version zu veröffentlichen.

---

## ✅ Schritt 1: Version in `pyproject.toml` aktualisieren

Öffne die Datei:
```powershell
code pyproject.toml
```

Ändere die Version (z.B. von `0.1.9` zu `0.1.10`):
```toml
[project]
name = "openbalance"
version = "0.1.10"
```

Speichern mit `Ctrl + S`.

---

## ✅ Schritt 2: Änderungen überprüfen

```powershell
git status
```

Erwartet: Geänderte Dateien sollten angezeigt werden (z.B. `pyproject.toml`, `kinematics.py`, etc.)

---

## ✅ Schritt 3: Alle Änderungen hinzufügen

```powershell
git add .
```

---

## ✅ Schritt 4: Änderungen committen

```powershell
git commit -m "Add [FEATURE_NAME] and bump version to 0.1.10"
```

Beispiel:
```powershell
git commit -m "Add motion derivatives calculation and bump version to 0.1.10"
```

---

## ✅ Schritt 5: Zu GitHub pushen

```powershell
git push origin main
```

Authentifiziere dich im Browser, falls nötig.

---

## ✅ Schritt 6: Git Tag erstellen

```powershell
git tag v0.1.10
```

---

## ✅ Schritt 7: Tag zu GitHub pushen

```powershell
git push origin v0.1.10
```

Erwartet:
```
To https://github.com/dryride/OpenBalance
 * [new tag]         v0.1.10 -> v0.1.10
```

---

## ✅ Schritt 8: Release im Browser erstellen (TRIGGERT GitHub Actions!)

1. Gehe zu: **https://github.com/dryride/OpenBalance/releases**
2. Klick auf **"Draft a new release"**
3. Wähle das Tag: **v0.1.10**
4. Titel: **Release 0.1.10**
5. Beschreibung (optional): z.B. 
   ```
   - Add motion derivatives calculation (velocity, acceleration, jerk)
   - Improve version management
   ```
6. Klick **"Publish release"**

---

## ✅ Schritt 9: GitHub Actions überwachen

Gehe zu: **https://github.com/dryride/OpenBalance/actions**

Dort solltest du sehen:
- 🔄 "Publish to PyPI" Workflow läuft
- ✅ Paket wird gebaut und zu PyPI hochgeladen

---

## ✅ Schritt 10: Neue Version auf PyPI überprüfen

Nach ~2-5 Minuten:

Gehe zu: **https://pypi.org/project/openbalance/**

Die neue Version `0.1.10` sollte dort auftauchen! 🎉

---

## 📝 Vollständiges Kommando-Skript (zum Kopieren)

```powershell
# 1. Status prüfen
git status

# 2. Änderungen hinzufügen
git add .

# 3. Committen
git commit -m "Add motion derivatives calculation and bump version to 0.1.10"

# 4. Zu GitHub pushen
git push origin main

# 5. Tag erstellen
git tag v0.1.10

# 6. Tag pushen
git push origin v0.1.10

# Dann: Release im Browser unter https://github.com/dryride/OpenBalance/releases erstellen
```

---

## 💡 Tipps für nächste Releases

- Ersetze `0.1.10` mit deiner neuen Versionsnummer
- Folge Semantic Versioning: `MAJOR.MINOR.PATCH` (z.B. `0.2.0` für neue Features)
- Der Release-Name im Browser kann mit `--generate-notes` automatisch generiert werden
