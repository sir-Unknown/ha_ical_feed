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

## Releases

1. Set `version` in `manifest.json`, and `homeassistant` in `hacs.json` when the release needs a newer Home Assistant.
2. Add a section for the version to `CHANGELOG.md`. It becomes the release notes that users read under **Settings → Updates**; put what users have to do first.
3. Push a tag like `v0.5.0`. A tag like `v0.6.0b1` becomes a pre-release, which only reaches users who turned on pre-releases.
