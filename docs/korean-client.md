# Korean Google Play client

The Windows fork targets **Guardian Tales KR 3.59.0 (435)**. The portable launcher keeps its own `Player data` folder next to `Application`. It can run without a network connection once the game data and a local save have been installed. The Korean game APKs and exported local account are separate inputs.

## Start the Windows launcher

[Download the latest KR launcher for Windows x64](https://github.com/Vojaka894584/saveheavenhold-kr/releases/latest/download/Guardian-Tales-Launcher-Windows-x64.zip) and extract the entire ZIP into a writable folder. On a fresh installation, follow [Rebuild the content from local files](#rebuild-the-content-from-local-files) before selecting a save.

1. Open `Launcher.exe` in the Korean launcher folder. If **Setup → Game files** shows `kr-3.59.0-device-dump`, leave the game files in place.
2. Choose **Setup → Local account → Select save ZIP**. Pick a local server export containing `server.sqlite3` and `server.sqlite3.sha256` at the ZIP root. Keep the original ZIP as a backup. This does not sign in to a Korean online account.
3. For the dashboard, choose **Server only** on the Play page, start the session and open the web panel.
4. For Android, use a dedicated non-main MuMu Player 12 instance running Android 12. Keep the online game on its own instance. Start the offline instance, leave it on the home screen and choose **Refresh MuMu**. Select that instance and press **Play**. The launcher can install the verified Korean APK pair when the game is absent. If the game prompts for login, use Guest.
5. Choose **Stop** before closing the emulator. If a session ended unexpectedly, use **Restore MuMu** in the same profile. See the [Windows guide](windows-launcher-preview.md) for shared controls and troubleshooting.

An account ZIP is required for Play in the launcher. Source checkouts default to a separate profile under the local application data directory. Use `GTKR_PROFILE` to explicitly select another launcher profile. Do not mix the official application data with an offline save.

## Rebuild the content from local files

In Setup, choose the directory containing `com.kakaogames.gdtskr`, the package directory itself or its `files` directory. Select both APKs when prompted. Keep the following files together outside the source checkout.

```text
KR/
  com.kakaogames.gdtskr/
    APKs/base.apk
    APKs/split_config.arm64_v8a.apk
    files/                         complete game resources
    cache/                         four binary tables and strings-bin-enUS
  Offline_3.59.0/
    app-info.json                  KR configuration response
    assetbundle-version            matching local bundle version
    live_api.json                  public response metadata with body_sha256
    static_data_get.bin            original compressed static table response
    resource-hashes.json           optional relative path to SHA-256 inventory
    media/                         optional banners and regional terms
    static_data/                   optional French and Korean string resources
    map_hashes.json                optional map names to SHA-256 inventory
    story_handles.json             required with map_hashes.json
    story_map_events.json          required with map_hashes.json
```

The importer uses the locally saved public startup response. No online account or live API request is used by the importer. It checks the response digest, validates the individual table checksums and compares each binary table against the device cache. It converts blank record separators to the internal format used by the server's content readers. The game receives the original Android resource files, including its index, plus locally assembled download archives. The version and Android package must match across all splits. Optional story interaction records are included only when the corresponding installed tilemap matches its saved hash. Without those catalogs, some story interactions will be unavailable.

After gameplay overrides, the server restores the blank separators and the terminal empty record observed in the 3.59.0 Korean response. Regional overrides leave the other service's calendar intact.

### Download failed at 0/0 MB

If the CDN log shows repeated HTTP 404 responses for `Title/touch_to_start_*.png`, check the original dump's `files/Title/` directory. The KR client can request these localized images individually after the initial download. Imports now include title resources from the device and the base APK in both the initial archive and the CDN catalog. For an older installation missing those images, stop the session and reimport the complete game files with the updated launcher. Keep the existing local account.

## Compatibility and checks

| Setting | Korean profile |
| --- | --- |
| Package and application ID | `com.kakaogames.gdtskr` · `441530` |
| Version and resource build | `3.59.0` · `435` · `03476` |
| Server information | Region 1, World 1, Build 2, midnight reset, UTC+09 |
| Distribution | `/live/kr/03476/master-kr-v3.59.0` |
| Local calendar | `KakaoKorea` with Korea Standard Time for offset-free regional dates |

**Observed on the host.** The 24 December 2026 import verified 14,471 resource entries and 41 reference files. The two KR APK manifests matched. The device resources and the embedded APK files matched 1,604 existing story interaction records. The Korean startup response contained 130 validated records. A temporary local guest connected and reconnected, retrieved the starter profile and loaded the local dashboard. The server returned the Korean event calendar, including raid season 50 starting 26 December at midnight KST. Automated tests also exercise Global client selection, APK mismatch handling and restoration logic.

**Windows package.** The packaged runtime served the Korean resource index and initial archive, French and Korean text resources, server information, all 130 startup records and the web dashboard. In a separate temporary profile the launcher save importer accepted a synthetic local export. The backend returned its account, collection and lobby responses. No existing player account was used. The prepared profile opened Setup with the save picker enabled.

**KR 3.59.0 download retry.** The installed profile received nine missing localized title images without replacing the initial Android archive. The packaged launcher verified all 14,480 resource entries and 41 reference files. After a CDN reload, all nine HTTP responses matched the device files byte for byte. The MuMu retry then fetched all nine images successfully and continued to guild and raid resources. Automated tests cover the initial archive and a fresh CDN catalog on a new import.

**Android verification remains open.** The initial download on a fresh instance with the updated importer, entering the lobby, and completing a Korean raid still require in-game confirmation. The original project's European playthroughs cover earlier builds. The supported ZIP format and the original 3.57-only JSON snapshot importer are separate. Online purchases and official matchmaking are outside the local server. Uncached optional content may be unavailable.

## Windows build

Use the [Windows build instructions](windows-launcher-preview.md) with a new output directory. The builder supports the traditional Tcl/Tk folders and Windows Python distributions with an embedded Tcl library. Build output excludes the player profile and game data. Use the launcher from this fork for Korean profiles. Upstream Windows self-updates are disabled to keep the regional implementation installed.
