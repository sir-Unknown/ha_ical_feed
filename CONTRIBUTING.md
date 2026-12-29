# Contributing

## Development

```bash
uv sync
uv run pytest --cov=custom_components.ical_feed
uv run ruff check . && uv run ruff format --check .
uv run mypy
```

Run `uv run pre-commit install` once to run ruff and mypy before every commit.

GitHub Actions run the same checks on every push, together with hassfest and the Marketplace validation, and every week against the newest Home Assistant beta.

## Why the feed is written without a library

`custom_components/ical_feed/ical_writer/` writes the iCal text itself. It imports nothing from Home Assistant or the rest of the integration, so it can become a library of its own. `tests/test_manifest.py` guards that.

In December 2026 we compared it with the libraries on PyPI, by writing the same feed with `icalendar` (6.3.1 and 7.3.3) and `ical` (14.4.0):

- **Series:** Home Assistant returns every occurrence of a recurring event separately. None of the libraries we tried turns those back into one series, so `series.py` stays, whichever library writes the text.
- **Versions:** Home Assistant pins `icalendar` for `caldav`, and `ical` for `local_calendar`, `local_todo`, `remote_calendar`, and `google`. Asking for another version can replace the one those integrations need.
- **Output:** `icalendar` starts daylight saving time an hour late in the time zone it writes. `ical` drops the time zone of moved occurrences, describes some time zones wrong, and writes lines that are too long. Neither removes all control characters.

`icalendar` came closest. Look at it again when the integration moves to Home Assistant Core, where the pinned versions are no longer a problem, or when the feed needs much more of the iCal standard.

`ical` is a development dependency: the tests read the feed back with it, as a second opinion.

## Releases

1. Set `version` in `manifest.json`, and `homeassistant` in `hacs.json` when the release needs a newer Home Assistant.
2. Add a section for the version to `CHANGELOG.md`. It becomes the release notes that users read under **Settings → Updates**; put what users have to do first.
3. Push a tag like `v0.5.0`. A tag like `v0.6.0b1` becomes a pre-release, which only reaches users who turned on pre-releases.
