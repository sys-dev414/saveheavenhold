# Korean Google Play client

The shared launcher supports **Guardian Tales KR 3.59.0 (435)** alongside Global 3.57 and 3.58. The game files and local account ZIP are separate inputs. Keep the original ZIP as a backup.

## Select a profile

1. Stop the active session and restore the emulator if prompted. In **Setup → Game files**, use **Select game folder** on first installation or **Change game files → Game folder and APKs** if Global is installed. Select the [matching KR files](#rebuild-the-content-from-local-files). The launcher detects the region from the folder or prepared manifest and activates it after verification.
2. Use **Open data folder** to check the active profile. On a Global installation, KR gets a separate `regions/KR` folder. An existing standalone KR installation with a recognized content manifest keeps its original location and uses `regions/Global` for Global. Switching profiles leaves saves and installed files in place.
3. Check that Setup shows **KR 3.59.0**. Choose **Local account → Select save ZIP** to import a local server export with `server.sqlite3` and `server.sqlite3.sha256` at its root. If the launcher identifies a Global backup, check that the destination is KR and choose **Yes** to import a copy. You can import the same ZIP in each profile. Progress is independent after import.
4. Choose **Server only** for the dashboard. For Android, use a dedicated offline instance with the KR package. On Windows, use a non-main MuMu Player 12 instance running Android 12. Refresh the instance list, select the instance and click **Play**. Choose Guest if prompted. Keep online play on a separate instance.
5. Once both regions are installed, use the selector beside the session status in the top right to switch between them with the session stopped. The launcher remembers the selection. With only one region installed it opens that profile automatically and hides the selector. See the [Windows guide](windows-launcher-preview.md) for shared setup and troubleshooting.

## Rebuild the content from local files

In Setup, choose the directory containing `com.kakaogames.gdtskr`, the package directory itself or its `files` directory. The APKs can also be selected from a separate folder. Keep the cache beside `files` and the offline snapshot beside the package directory, outside the source checkout.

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

**Verification limits.** The contributor tested a Windows package. A separate local test imported KR resources, served the dashboard and started the game on MuMu using a copy of a Global save. Full raid completion, a clean installation through the integrated launcher, both packaged launcher updates and in-game verification on macOS remain open. The supported ZIP format and the original 3.57-only JSON snapshot importer are separate. Online purchases and official matchmaking are outside the local server. Uncached optional content may be unavailable.

## Credits

The initial Korean client support and Windows verification were contributed by [Vojaka894584](https://github.com/Vojaka894584/saveheavenhold-kr).
