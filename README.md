# logrot-cli

logrot-cli is a stdlib-only rotator for nginx access logs. A run scans the
log directory, gzips every file at or above `--max-bytes`, empties the live
file, then prunes the oldest archives down to `--keep`.

Source: https://github.com/aipers-88/logrot-cli

## Quick start

```sh
python -m logrot.cli --dir /var/log/nginx --max-bytes 10485760 --keep 7
```

Preview the same pass without touching the filesystem:

```sh
python -m logrot.cli --dir /var/log/nginx --max-bytes 10M --dry-run
```

## Options

| Flag | Default | Meaning |
| --- | --- | --- |
| `--dir` | required | directory that holds the live logs |
| `--max-bytes` | `10M` | rotate at or above this size; `B`, `K`, `M`, `G` suffixes allowed |
| `--keep` | `7` | archives to retain, oldest removed first |
| `--pattern` | `*.log` | glob used to find live logs |
| `--dry-run` | off | print the plan and leave files alone |
| `--json` | off | print the report as JSON |

Sizes are case-insensitive and use binary multiples, so `10M` equals 10485760
bytes.

## Sample output

```sh
$ python -m logrot.cli --dir /var/log/nginx --max-bytes 10M --keep 2
rotated 2 file(s), removed 1 archive(s)
  access.log.20240401T091500Z.gz
  error.log.20240401T091500Z.gz
```

The JSON form suits cron wrappers and monitoring:

```sh
$ python -m logrot.cli --dir /var/log/nginx --max-bytes 10M --json
{
  "rotated": ["access.log.20240401T091500Z.gz"],
  "skipped": ["error.log"],
  "removed": [],
  "dry_run": false
}
```

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | pass finished, with or without work |
| `1` | directory missing or an archive could not be written |
| `2` | argument validation failed |

## Tests

```sh
python -m unittest discover -s tests -v
```

The suite builds throwaway directories under `tempfile`, so it never touches
real nginx logs. Retention is covered for `--keep 0` and repeated passes.

Run it hourly from cron; a pass exits non-zero only on real failures, so a
wrapper can alert on the exit status alone.
