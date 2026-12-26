# Instructions for AI tools

Home Assistant integration that warns when a backup is too old. **This repo is public:** never commit real names, addresses, entity names
or webhook addresses from someone's home.

- It only watches. It must never start, change or delete a backup.
- A check only reports when the backup last worked. Whether that is good is decided in one place, `status.py`.
- If a check cannot find out, it raises `CannotCheck`. Never report success on a guess.
- A new check: one class in `checks/`, an entry in `CHECKS`, texts in `translations/en.json`, a test, and a row in the README.
- Changes to entities or settings can break other people's automations. Say so in the commit and keep existing setups working.
- Tests: `pip install -r requirements-test.txt ruff`, then `ruff check . && ruff format --check .` and `pytest`.
- Never add co-author, "Generated with" or other AI attribution lines to commits or pull requests (no Claude, Codex or other tools).
