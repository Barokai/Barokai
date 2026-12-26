# AGENTS.md

GitHub profile page of Barokai. `README.md` is what visitors see; it is generated
by `scripts/build.py`, so edit the script, not the page.

## Rules

- Nothing may show that commits happen Monday to Friday, 07:00-17:00 Vienna time:
  no clock times, weekday breakdowns, streaks, activity graphs, "last updated"
  stamps or third-party stats widgets. Date-based figures filter with
  `is_working_hours` first.
- Never commit, push or run the workflow manually during those hours.
- This repo and its Actions logs are public: never request or print names of
  private repositories.

## Run

```powershell
$env:GH_TOKEN = gh auth token
```

```powershell
python scripts/build.py
```

The workflow `.github/workflows/update.yml` runs every Sunday. It needs the secret
`PROFILE_TOKEN`: a fine-grained token for all own repositories with read access to
Metadata, Contents and Pull requests.

GitHub switches off scheduled workflows in public repos after 60 days without
activity. If that happens, enable it again on the Actions tab.
