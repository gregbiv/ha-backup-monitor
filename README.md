# Backup Monitor for Home Assistant

> [!WARNING]
> **Work in progress.** This is an early version of a hobby project. It is tested, but it has not run in many homes yet. Settings and entities may still change, and there is no promised support. Don't make it the only thing that watches a backup you cannot lose.

**Do your backups still run?** Most backup tools can tell you when a run fails. Hardly any can tell you when nothing happens at all: the phone app that was signed out months ago, the disk that is no longer mounted, the scheduled job that vanished with an update.

Backup Monitor asks one question about every backup: **when did it last work?** If that is too long ago, a sensor turns on, and your automation can send you a message.

It only watches. It never starts, changes or deletes a backup.

- [How it works](#how-it-works)
- [What it can check](#what-it-can-check)
- [Install](#install)
- [Add a backup](#add-a-backup)
- [Get a message](#get-a-message)
- [Entities](#entities)
- [Examples](#examples)
- [Report format](#report-format)
- [Watch the monitor itself](#watch-the-monitor-itself)
- [Good to know](#good-to-know)
- [Add your own check](#add-your-own-check)

## How it works

```mermaid
flowchart LR
    A[Phone, NAS, server, cloud] --> B{Check}
    B -->|last good backup| C[Too old? Failed?]
    C --> D[Problem sensor]
    D --> E[Your automation]
    E --> F[Telegram, phone, light, ...]
```

You add each backup in the app, choose how it is checked, and say after how long you want to be warned. The rules, the sensors and the message are the same for every kind of backup.

## What it can check

| Check | A backup happened when | Use it for | Your files must be visible to Home Assistant |
|---|---|---|---|
| **The backup sends a signal** | It calls an address at the end | Any script on any computer: another NAS, a server, a PC | No |
| **Existing sensor** | The sensor shows a new time | Anything another integration already shows, such as Home Assistant's own backup | No |
| **Newest file in a folder** | A new file arrived | Phones that upload photos, cameras, database dumps | Yes |
| **Copy of a folder** | Nothing is missing in the copy | A second disk, a mounted share | Yes |
| **Status file** | The file says so | Backup scripts on the same machine | Yes |

Not sure? If you can add one line to your backup script, take **the backup sends a signal**.

## Install

You need Home Assistant 2026.12 or newer.

1. Go to **Settings > Marketplace** and select **Add from link**.
2. Enter `gregbiv/ha-backup-monitor` and install it. Home Assistant asks you to connect GitHub if you have not done that yet.
3. Restart Home Assistant.

By hand: copy `custom_components/backup_monitor` into the `custom_components` folder of your configuration, and restart.

## Add a backup

1. Go to **Settings > Devices & services > Add integration** and choose **Backup Monitor**.
2. Choose how the backup is checked.
3. Give it a name, fill in the form, and set **Warn after**.

Add the integration again for the next backup. To change one later, open its menu and choose **Reconfigure**.

**How long should "Warn after" be?** Longer than the normal gap between two backups, plus some slack:

| The backup runs | Warn after |
|---|---|
| Every day | 2 days |
| Every week | 9 days |
| Whenever somebody takes photos | 14 days |

### The backup sends a signal

After the form you get a secret address. Call it when the backup **worked**:

```sh
restic backup /data && curl -fsS --retry 5 -X POST "http://homeassistant.local:8123/api/webhook/SECRET"
```

To report a failure right away, instead of waiting until the backup is overdue:

```sh
curl -fsS --retry 5 -X POST "$URL" -d '{"result": "failed", "message": "disk full"}'
```

- The address is the password. Anybody who has it can report a backup.
- By default only signals from your local network count. Turn that off for a server outside, and reach Home Assistant through HTTPS.
- Home Assistant answers a wrong address like a right one. Run your script once and look whether **Last backup** changes.

### Newest file, copy of a folder, status file

Home Assistant may only read folders it is allowed to. Its media folder always works. Other places need [`allowlist_external_dirs`](https://www.home-assistant.io/integrations/homeassistant/#allowlist_external_dirs), and in a container they must be mounted. Reading is enough.

### Existing sensor

Choose a sensor whose state is the time of the last good backup. If the other integration also has a sensor that turns on when a backup failed, add it as the second one.

## Get a message

The blueprint sends one message when a backup gets a problem, and a reminder on Sundays, once a month, or never:

> 🔴 Phone: no new files for 14 days.

1. [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fgregbiv%2Fha-backup-monitor%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fbackup_monitor%2Fnotify.yaml)
2. Select the **Problem** sensors of your backups.
3. Under **Send**, add the action you want and use `{{ message }}` as the text.

For Telegram, set up the [Telegram bot](https://www.home-assistant.io/integrations/telegram_bot/) integration first. The action is then:

```yaml
action: notify.send_message
target:
  entity_id: notify.your_telegram_chat
data:
  message: "{{ message }}"
```

A problem has to last ten minutes before you hear about it. A restart of Home Assistant neither repeats a message nor swallows one.

You can also write your own automation. Trigger on a **Problem** sensor turning on, and read the attribute `reason`.

## Entities

Every backup becomes a device with three entities:

| Entity | Shows |
|---|---|
| **Last backup** | When the last good backup was |
| **Problem** | On when you should do something. Attributes: `reason` in plain words, and `since` |
| **Status** | One of the words below |

| Status | Meaning | Problem |
|---|---|---|
| `ok` | The last good backup is recent enough | No |
| `waiting` | There was none yet, but there is still time | No |
| `overdue` | The last good backup is too old, or the first one never came | Yes |
| `failed` | The backup reported a failure, and none has worked since | Yes |
| `cannot_check` | The folder, file or sensor has not been readable for an hour | Yes |

A retry that is still running does not hide a failure. Only a backup that worked does.

## Examples

**Photos from a phone.** An app uploads them to a share on the NAS. *Newest file in a folder*, warn after 14 days. Nobody may have taken a photo for two weeks, so treat the message as a question.

**restic, Borg, rsync or rclone.** *The backup sends a signal*, with the line above at the end of the script.

**Second disk.** A job copies a folder once a week. *Copy of a folder*, warn after 9 days. It tells you how many files are missing.

**Home Assistant itself.** *Existing sensor* with `sensor.backup_last_successful_automatic_backup`, warn after 2 days.

**Database dumps.** *Newest file in a folder* with the folder of the dumps, warn after 2 days.

## Report format

The signal and the status file use the same JSON:

```json
{"result": "ok", "last_success": 1797451026, "message": "12 new files"}
```

| Key | Meaning |
|---|---|
| `result` | `ok`, `failed` or `running`. Required in a signal with a body |
| `last_success` | Unix time in seconds of the last good backup. A signal with `ok` may leave it out, then it is now. In a file, keep the old value when a run fails, and use `0` if there was none yet |
| `message` | Shown as the reason when the result is `failed` |

A signal without a body means `ok`. Write a status file under another name and rename it, so it is never read half written.

## Watch the monitor itself

If Home Assistant is down, it cannot warn you. If you have a second machine that checks websites, for example with [Uptime Kuma](https://github.com/louislam/uptime-kuma) or [Gatus](https://github.com/TwiN/gatus), point it at:

```
http://homeassistant.local:8123/api/backup_monitor/health
```

| Answer | Meaning |
|---|---|
| `200` | Every backup is being watched |
| `503` | A check is stuck or cannot read its source, or no backup has been added |
| `404` or nothing | The integration or Home Assistant is not running |

It needs no login and reveals nothing else. An old backup is not an error here, because Home Assistant tells you about that. It also does not prove that your messages arrive, so send yourself a test now and then.

## Good to know

- **A recent backup is not a good backup.** Only restoring something proves that. Try it from time to time.
- **Newest file** uses the time a file arrived, not the date of the photo. Moving, renaming or changing permissions can look like a new file.
- **Copy of a folder** compares names and sizes, not contents. It runs once a day at 00:05, because it wakes sleeping disks, and not again after a restart. *Last backup* then means "everything was copied until".
- Hidden files are ignored.
- Signals that arrive while Home Assistant is down are lost. `--retry` and some slack in **Warn after** take care of that.
- If you already run [Healthchecks](https://github.com/healthchecks/healthchecks) or Uptime Kuma, they do the signal part very well. Backup Monitor is for having it in Home Assistant, together with folders and sensors.

## Add your own check

A check only finds out when the backup last worked. It does not decide whether that is good. One class in `custom_components/backup_monitor/checks/` is enough:

```python
class TapeLibrary(Check):
    """Ask the tape library."""

    max_age = timedelta(days=9)  # suggested "Warn after"
    interval = timedelta(hours=1)  # how often to look
    # at = time(0, 5)  # or once a day at this time; interval is then the wait after an error

    @staticmethod
    def fields():
        return {probatio.Required("host"): TextSelector()}

    async def poll(self) -> Report:
        try:
            last = await ask(self.config["host"])
        except OSError as err:
            raise CannotCheck("the library does not answer") from err
        return Report(last_success=last)
```

1. Add the class to `CHECKS` in `checks/__init__.py`.
2. Add its texts to `translations/en.json`. A test tells you if one is missing.
3. Add a test.

The form, the sensors, the messages and surviving restarts come by themselves. `checks/base.py` explains everything a check can do, including reacting to something instead of polling.

Before you write one, see whether the signal or an existing sensor already does the job.

### Files

| File | Does |
|---|---|
| `status.py` | The rules: ok, overdue, failed and so on. No Home Assistant code |
| `checks/` | The ways to check a backup |
| `coordinator.py` | Runs a check and remembers what is known |
| `config_flow.py` | The forms |
| `health.py` | The address for other monitors |

### Tests

```sh
pip install -r requirements-test.txt ruff
ruff check . && ruff format --check . && pytest
```

## Ideas

Not promised, in no order: polling a web address for JSON, translations, a list of allowed file types, a listing in the marketplace catalog.

## License

[MIT](LICENSE)
