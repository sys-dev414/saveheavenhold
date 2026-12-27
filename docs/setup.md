# Setup and usage

For a packaged installation, use the [Windows](windows-launcher-preview.md) or [macOS](../experiments/macos-launcher/README.md) guide. For a source checkout with an existing account, start with [save restoration and client setup](../README.md#set-up-an-imported-account). The synthetic demo below uses temporary test inputs.

## Requirements

- Python 3.11 or newer, including its standard `ssl` and `sqlite3` modules.
- OpenSSL for generating development certificates. The [MuMu bridge](mumu-client.md) uses a separate certificate directory from the host-only demo.
- Docker only if you want the optional isolated tests.
- A matching APK and compatible resource set for APK integration; the
  [offline content guide](offline-content.md) explains prepared packs.

Commands below run from the repository root. On Windows, `py -3.11` can replace
`python`. The core server and synthetic demo use the Python standard library.
Use a virtual environment for the standalone dashboard, which can install
[artwork and name readers](dashboard.md#services-and-artwork) on first use.

## Generate local TLS files

```sh
python scripts/generate_dev_cert.py
```

This writes `local/tls/localhost-cert.pem` and `localhost-key.pem`. The certificate
lasts 30 days and covers `localhost` and `127.0.0.1`. The script does not overwrite
existing files or install trust in an operating system or emulator. To generate
a replacement in another directory:

```sh
python scripts/generate_dev_cert.py --output local/replacement-tls
```

Use `--openssl PATH` if OpenSSL is not found. Client tests require trust in the
certificate they actually receive; see [client integration](client-integration.md)
for the separate APK certificate requirements.

## Run the synthetic demo

```sh
python -m guardian_tales demo
```

The demo starts listeners on unused local ports, exercises TLS, three Pong
responses, local guest identity, an empty profile, and platform HTTPS, then closes
the server and discards its temporary database. Its JSON result should contain
`"result": "PASS"`. It does not open or test an APK.

## Run the persistent backend

```sh
python -m guardian_tales serve
```

Open `http://127.0.0.1:17657/health`. Stop with Ctrl+C. Restarting with the same
`--data-dir` keeps the UUID, prologue selection, inventory, supported rewards and
diagnostic counters. The default state directory is `local/state`.

```sh
python -m guardian_tales serve --data-dir local/my-save --cert-dir local/tls --reference-dir local/reference
```

| Option | Default | Meaning |
|---|---|---|
| `--data-dir` | `local/state` | Writable SQLite account/state directory |
| `--cert-dir` | `local/tls` | TLS certificate and key directory |
| `--reference-dir` | `local/reference` | Optional externally supplied bootstrap data/catalog |
| `--api-port` | `10100` | Binary game TLS listener |
| `--auth-port` | `10500` | Platform HTTPS listener |
| `--status-port` | `17657` | Plain HTTP health listener |
| `--raid-panel-port` | `17658` | Integrated [dashboard](dashboard.md) for Game modes and Inventory |
| `--run-seconds` | `0` | Stop automatically after this many seconds; zero waits for Ctrl+C |

`GT_CERT_DIR` and `GT_REFERENCE_DIR` can set the corresponding default directories.
Explicit command-line paths take precedence. All listeners bind to IPv4 loopback;
there is no public-listen option. Platform configuration advertises the default
health/CDN ports; changing the health listener does not rewrite those web URLs.

Back up the state database **after stopping the backend**. To try a separate new
account, use a different data directory. Do not commit or share the database: it
contains the local signing key and guest token as well as game state.

## Add free gems

Use **Inventory → Account** in the standalone web panel after closing the game
and stopping the backend. [Local administration](administration.md)

## Serve preserved resources

After importing a matching content pack, start the backend with
`--reference-dir local/client-data/reference` and the CDN in a second terminal:

```sh
python -m guardian_tales assets --resource-root local/client-data/resources/files --reference-dir local/client-data/reference
```

See the [download and import steps](offline-content.md) for exact file placement.
The imported data and writable account directory `local/state` are separate.

For other preservation copies, supply their roots instead:

```sh
python -m guardian_tales assets --resource-root "/preservation/base/resources/files" --resource-root "/preservation/supplement/resources/files"
```

Each root needs the matching `manifest.json` two directories above it. Later
roots override matching paths from earlier roots. Replace the example paths with
your own copies; these files are not in the repository. See the exact
[manifest format](reference-data.md#preservation-manifest).

The CDN listens on `127.0.0.1:18080`. Use `--port`, `--run-seconds`, and optionally
`--journal local/assets.jsonl`. A journal records URL paths and response status,
not request headers, cookies, or query strings. Stop the CDN separately with Ctrl+C.
Android uses port 18080. If the host CDN uses `--port 18081`, pass
`--cdn-port 18081` to the [Windows bridge](mumu-client.md#4-run-a-short-routing-check-then-the-play-session).

## Build on-demand resource archives

The client can request group ZIPs such as `AssetBundles/Android/ondemand/<group>.zip`
as well as individual bundles. To assemble these archives from your preserved
resources, run this repository script:

```sh
python scripts/build_ondemand_archives.py --resource-root "/preservation/base/resources/files" --resource-root "/preservation/supplement/resources/files" --output local/ondemand-pack
```

The output directory must be new or empty, outside the source resource roots.
Later inputs override earlier matching files. Use repeated `--group NAME` options
to select specific groups; the default builds every available group. ETag files
and paths outside the on-demand subtree are excluded. Sources are read only.

Add `--resource-root local/ondemand-pack/resources/files` to the CDN command
alongside your original resource roots. The output includes its own preservation
manifest. ZIP members are relative to the on-demand directory, including the
group name, as the native extractor expects. This tool packages available files;
it does not retrieve missing resources or establish regional content completeness.

## Optional package installation

```sh
python -m pip install .
gt-local serve
```

Installation needs setuptools for the build but adds no runtime dependencies.
`gt-local` exposes the same commands as `python -m guardian_tales`. Runtime paths
are relative to your working directory, not the installed package directory.

## Identify a save backup

With the session stopped, use **Setup → Local account → Export save ZIP**.
The suggested name includes the exporting region and game version, for example
`guardian-tales-save-import-Global-3.58.0-20261226-120000Z.zip`. After a
rename, you can still check `save-info.json` inside the archive. It records
the source profile's region, game version and Android version code at export.
If the installation cannot identify a version, the filename omits it and the
version fields are null. You can still back up the account.

**Select save ZIP** checks the database and checksum before importing a working
copy. On Windows and macOS, if the backup identifies a different region, the
launcher asks whether to continue. Check the source and destination shown in the
prompt. A KR save can include heroes or items missing from Global, which may
prevent the game from starting. Choose **Yes** to continue or **No** to cancel.
The ZIP remains unchanged and progress in the two profiles stays independent.

The backup label never selects a profile. Older ZIPs without a readable region
label still work, but the launcher cannot warn about their origin. When using
**Choose Drive folder** or retrying installation, the game files determine the
destination. Cancelling the save import keeps any game files already installed.

An empty state folder can be reused. If it contains any files, including hidden
ones, the launcher keeps them and refuses to replace the folder. Keep your ZIP
private because it contains your account.

## Local storage

The optional CDN request journal (`cdn-requests.jsonl` in the launcher) keeps
recent requests and responses. At 4 MiB it retains the latest complete lines
from the last 2 MiB and continues in the same file. A full or read-only journal
does not interrupt delivery. This private log is separate from the [rendered
art cache](dashboard.md) and is never copied into diagnostics.

## Copy diagnostics

On Windows and macOS, click **Copy diagnostics** in the launcher footer after a
problem. Wait for **Copied!**, paste into a draft and review it before sharing.
Nothing is uploaded. Include what you clicked and what you expected.

The report covers the selected profile, public versions, installation status,
certificates, services, save presence and the latest launcher error category.
**Game files** is the approximate size of this profile's installed content in
MiB. It excludes other regions, saves and launcher backups. Slow or unreadable
folders can show **Unavailable**.

**Catalogs** checks known files listed in the manifest against their sizes and
SHA-256 digests when supplied. It names up to three problems and counts the rest.
**Not listed** means an older manifest contains no entries for this check.
Imported APKs get size checks only. Use **Verify content** for a full check.

**Last import** uses only the source label of a successful launcher import in
this process, separately for each profile. A different region or version is a
compatibility hint. This does not inspect individual heroes or items. Older
saves, unlabelled ZIPs and imports from previous launcher runs have no label here.

**Backend process** shows whether the local worker is alive. **Backend** shows
the service state. After you stop the backend from the web panel, the worker
can remain running to accept a restart. In that case the report says
**Stopped via web panel** and skips the health check. If the launcher cannot
confirm the service for this profile, it reports **Status unavailable**.

**CDN** checks the content worker and its registration for this profile and port.
A running worker alone does not confirm service readiness. The report shows local
notice settings separately from the latest notice issue in this backend session.
**Lobby notice history recovered** means the backend backed up and rebuilt the
generated history. **Local lobby notice skipped** means startup continued without
the optional notice. Neither message includes file paths or notice contents.

For an in-game issue, copy while the launcher's backend is running. The report
checks its local health endpoint for version mismatches, unsupported requests,
interrupted or invalid messages and rejected requests. It lists up to four
distinct rejected operations, most recent first, with the latest known reason
for each. For example, `Rejected: /preset/set-presets - Invalid or duplicate hero`
means the preset failed the hero check. Reasons are predefined categories.
Unrecognized errors and older backends without reason codes show **Reason
unavailable**. No exception messages or request values are copied.

A short `[ref XXXXXXXX-123]` points to the check in the backend code, including
when the reason is unavailable. It is derived only from the public module name
and source line. Developers can look it up from the matching release checkout
with `python -m guardian_tales.runtime.rejection_reasons XXXXXXXX-123`, replacing
the example with the reported reference. Line numbers may change between builds.

Backend uptime is shown as hours, minutes and seconds when available. A suffix
such as \`(x3)\` counts occurrences of the same error category or rejected route,
even if the reason changed. Counts above 9,999 show \`(x9999+)\`. Only errors
since the current backend started are included. Restarting it clears this list.
Reopening the game while the backend is still running keeps the same session.
If session data is unavailable, the launcher never substitutes historical totals.
Client-only crashes, rendering issues and freezes may leave no trace here.

The report excludes account identifiers, save contents, paths, device names,
network addresses, keys, raw logs, exception text and request bodies. Copying
does not open the save file, run emulator commands or change the session.

## Repair a launcher installation

Stop the session and open **Setup**. If the launcher opened the working region instead, choose **Change game files** and open the repair entry for the affected region.

1. Run **Verify content**. This checks the installed resources, references and any listed APKs against `content-manifest.json`. If they match the selected region and pass verification, the launcher can rebuild `manifest.json` and `import-report.json` without another download.
2. If the source manifest or game files are damaged, use **Repair game files** (or **Change game files** on a recognized installation). Select the original folder and APKs or the prepared pack for that region. **Retry installation** takes priority when a verified import is waiting to finish.
3. When replacing an incomplete installation, the launcher keeps its old directory under `local/client-data.backup-*`. This can take up several GB. Mode settings can carry over when the old manifest is readable and the static data matches. The account stays in its own state directory. No save import is needed.

The launcher keeps damaged preferences in a unique `.bak` file beside the original JSON before resetting them. Check your emulator selection again. If a damaged region marker leaves the region of an existing save unknown, restore `launcher-region.json` from a known good backup before continuing.

## Troubleshooting

| Symptom | Check |
|---|---|
| Missing certificate file | Run the certificate generator or pass the correct `--cert-dir` |
| Launcher shows **Stop pending** | Choose **Retry stop**. The launcher checks only the remaining processes. If it then asks you to **Restore MuMu**, select the original instance. |
| Launcher cannot read the MuMu recovery record | Keep the original instance and recovery files intact. Check that the selected profile's `local/android-bridge/session.json` is accessible before trying again. |
| Address already in use | Stop the earlier local process or choose another port |
| Certificate verification fails | Check the host name, issuer and both expiry dates in [Services](dashboard.md#services-and-artwork). For MuMu, use the same client certificate directory for the backend and bridge. |
| The launcher works but the source setup cannot connect | Check the active processes, paths, port numbers, client version and certificate directory in the [PyCharm troubleshooting guide](pycharm.md#when-the-launcher-works-but-pycharm-does-not). |
| Static-data request disconnects | Required bootstrap file is absent; configure `--reference-dir` |
| Resource request returns 404 | Check the root, manifest entry and actual file; manifest membership alone does not create files |
| A story stage disconnects | Identify the rejected route and stage ID. Compare the imported chapter and quest data with [campaign coverage](reference-data.md#main-story-and-completed-campaign-testing). The Inn clear has been verified on Android. |
| Attendance advances without an item | Check which calendar and reward policy the account uses. The optional imported-account attendance mock advances the day without granting a reward. [Daily Login and Guild Attendance](reference-data.md#daily-login-and-guild-attendance) |

Run `python -m guardian_tales COMMAND --help` for each command's options.
