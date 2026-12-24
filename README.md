# Guardian Tales Local Server · Korean client fork

**[Download the KR launcher for Windows x64 (ZIP)](https://github.com/Vojaka894584/saveheavenhold-kr/releases/latest/download/Guardian-Tales-Launcher-Windows-x64.zip)** · [Korean client setup](docs/korean-client.md) · [Release notes](https://github.com/Vojaka894584/saveheavenhold-kr/releases/latest)

For Korea **3.59.0 (435)**, extract the complete ZIP and run `Launcher.exe`. Bring your own KR game files and local save. If Setup already shows verified KR content, skip game import. Use a separate Android 12 instance for offline play.

The upstream releases and their in-game verification below cover the European builds. This fork keeps those profiles and selects the Korean distribution from matching content.

Run a private Guardian Tales server for one account on your computer. Play your save in the Android client or open the web dashboard without an emulator. Build teams, customize equipment, set up practice opponents and adjust the difficulty of individual stages.

| Start here | What you need |
| --- | --- |
| [Windows x64](#windows-launcher-quick-start) | The portable launcher and MuMu Player 12 |
| [macOS on Apple Silicon](#macos-launcher-quick-start) | macOS 13 or later and MuMuPlayer Pro |
| [Run from source](#set-up-an-imported-account) | Python 3.11+, Git and OpenSSL |
| [Dashboard only](docs/dashboard.md) | Choose **Server only → Start local session → Open web panel** in the launcher. No emulator required. |

**Bring your own game files and save.** The supported Global Google Play builds for Europe are **3.57.0 (431)** and **3.58.0 (433)**. The Korean Google Play profile targets **3.59.0 (435)**. Match the APKs and resources to the same build. Keep your original save ZIP somewhere safe. The game, game data and player accounts are distributed separately from the launcher.

[Inventory editor](#inventory-editor) · [Game modes](#game-modes) · [What works](#current-scope) · [Documentation](docs/README.md)

## Windows launcher quick start

1. [Download the latest KR Windows x64 ZIP](https://github.com/Vojaka894584/saveheavenhold-kr/releases/latest/download/Guardian-Tales-Launcher-Windows-x64.zip). Extract the entire ZIP into a writable folder and run `Launcher.exe`.
2. In **Setup → Select game folder**, choose your extracted game dump. Select `base.apk` and its matching ARM64 split together, or one complete `.apks` archive. For a prepared pack, use **Select manifest** with the original ZIP parts beside it.
3. Choose **Select save ZIP** and select your intact `guardian-tales-save-import-*.zip`. Wait for the game files and account checks to finish.
4. Start a dedicated Android 12 instance in MuMu Player 12. Leave it on the Android home screen, choose **Refresh MuMu** in the launcher, select the instance and click **Play**. For packs without APKs, use **Install / update APKs** first.
5. Choose **Login as Guest** if prompted. Check that the lobby shows your expected roster.

Keep `Player data` next to `Application`. The same launcher reuses your imported files and account on the next start. [Windows guide and troubleshooting](docs/windows-launcher-preview.md)

## macOS launcher quick start

1. Download the latest **macOS arm64** launcher ZIP from [Releases](https://github.com/yagoaresarmesto/saveheavenhold/releases). Extract the app to a writable folder and open **Guardian Tales - Local Launcher.app**. The app uses an ad-hoc signature. [Apple’s guide to opening a trusted app](https://support.apple.com/en-us/102445)
2. Use **Setup → Select game folder** for your extracted dump. Command-click `base.apk` and its matching ARM64 split together, or select a complete `.apks` archive. For a prepared pack, choose **Select manifest**. Use **Select save ZIP** for the intact account backup.
3. Install MuMuPlayer Pro. In the destination menu, choose **Create new instance…** or select a dedicated Android 12 instance. Click **Play**, confirm any game installation and choose **Login as Guest** if prompted.

For root and disk settings, profile location and update instructions, see the [macOS launcher guide](experiments/macos-launcher/README.md).

## Backups and updates

- **Back up progress.** With the session stopped, use **Setup → Local account → Export save ZIP**. Keep the ZIP outside the launcher folder. Restore it with **Select save ZIP** and supply the game files separately.
- **Update the KR launcher.** Stop the session and close the launcher. Extract the latest KR ZIP into a new folder. Copy your existing KR `Player data` folder next to the new `Launcher.exe` before starting it. Keep the original folder as a backup.
- **Update the Android game.** Stop the session. In **Setup → Game files → Change game files**, import the new matching files. Select your usual instance, click **Play** and confirm the upgrade. A supported upgrade from 3.57 to 3.58 keeps your local save.
- **Local certificates.** Starting a Windows or macOS launcher session renews the local root when it has expired or has less than 48 hours left. You can leave the launcher closed between sessions. [Standalone setups use a different renewal procedure](docs/mumu-client.md#replace-an-expiring-or-expired-ca).

## Inventory editor

With the launcher, choose **Open web panel** and go to **Inventory**. From source, run the standalone dashboard from the repository root after restoring your save and importing the matching content.

```powershell
.\.venv\Scripts\python.exe -m guardian_tales inventory-panel --open
```

Browse while playing. Before saving, close Guardian Tales and choose **Services → Game backend → Stop** in the panel. Keep the panel open. Review and confirm the edit, then **Restart** the game backend and reopen the game. Changes go to your working SQLite save. [Standalone dashboard on the default port](http://127.0.0.1:17661/)

| Inventory tab | What you can do |
| --- | --- |
| **[Heroes](docs/dashboard.md#heroes)** | Recruit missing heroes, level up, evolve, awaken, bless or reset them. **Max hero** applies eligible upgrades, including Ascension or Myth. The separate **Experimental** roster includes special characters and Raid bosses. |
| **[Equipment](docs/dashboard.md#equipment-and-relics)** | Add weapons, shields and accessories. Edit levels, limit breaks, engraving and options. Browse **Hidden Equipment** or [create a custom weapon](docs/dashboard.md#custom-weapons) by copying an owned exclusive and choosing its appearance. |
| **[Card](docs/dashboard.md#card)** | Search by name, effect, equipped hero or ID. Filter by bonus or ownership. Add one or all missing regular cards. Add or remove Hidden Cards individually. |
| **[Costume](docs/dashboard.md#costume)** | Browse Hero, Equipment and Illustration Costumes. Check compatibility and wearers. Add one or all missing outfits in a category. Manage Hidden Costumes separately. |
| **[Relics](docs/dashboard.md#equipment-and-relics)** | Add 1★–5★ relics or create a custom 5★ Scripture, Grail, Candelabrum or Bell. Custom basic options allow up to 100% in the effect’s native steps. Sub-options keep their usual limits. |
| **[Merch](docs/dashboard.md#merch)** | Browse owned copies or use **Add merch** to choose a piece and its stars. **Max merch** raises the selected copy to its family's highest stars and level. Both actions are free. |
| **Consumables** | Find an owned stack and change its quantity within the item limit. |
| **[Mastery & Collections](docs/dashboard.md#custom-collection-bonuses)** | [Plan Mastery](docs/dashboard.md#planning-a-mastery-allocation) for all four classes within a point budget, save browser presets and apply valid allocations. Preview, adjust and restore extra ATK, HP and DEF separately for heroes and items. |
| **[Account](docs/dashboard.md#account-consumables-and-mastery)** | Choose an owned hero as your portrait, equip a frame and collect badges. Select the active badge in-game. Edit your name, player tag, wallet and materials, then review the changes before applying them. |

**Add hero** lists the collectible heroes missing from the save, including collaborations. Each recruit starts at level 1 in its original form. Evolved, Ascended and Myth forms count as owned. The two Knights share one story choice, as do Fei and Mei. Saving checks ownership again, including when two tabs try to recruit the same hero. [Inventory controls and bulk actions](docs/dashboard.md#inventory)

**Before experimenting**, export a save ZIP. Some hidden items, boss attacks and mixed weapon appearances depend on the Android client. Removing an experimental hero can also delete entire presets that contain it. [Review what each removal clears](docs/dashboard.md#removing-experimental-content).

## Game modes

Open **Game modes** in the launcher’s web panel, the standalone dashboard or the [backend dashboard on the default port](http://127.0.0.1:17658/).

| Tab | What you can set up |
| --- | --- |
| **[Raid](docs/dashboard.md#raid-and-dungeon-kingdom-arena)** | Inspect four bosses on the encounter map. Select an original season or build a custom rotation with a boss and element per slot and a shared HP-per-bar setting. |
| **[DKA](docs/dashboard.md#raid-and-dungeon-kingdom-arena)** | Choose a rotation and day, preview the slime and practice between seasons. Your best damage, score and team persist until you change the rotation or slime. |
| **[Colosseum](docs/dashboard.md#colosseum)** | Build rival defenses with your heroes and gear. Arrange them on a four-column, five-row board, save variations and assign up to three practice opponents. |
| **[Guild Wars](docs/dashboard.md#guild-wars)** | Preview cooperative attack, cooperative defense, fortress siege and castle defense. Use the siege and Castle 21 presets for practice. |
| **[Meteor Excavation](docs/dashboard.md#meteor-excavation)** | Browse seasons by year, inspect daily missions and pickaxe rewards, activate a seven-day window or restore the original calendar. |
| **[Kama-ZONE](docs/dashboard.md#kama-zone)** | Choose an event season or switch to **Old Kamazone** for one of the 40 preserved permanent rotations in the matching pack. |
| **[Expedition](docs/dashboard.md#expedition)** | Enable Solo Expedition practice from the tab header. Pan and zoom the ten-district map, then select a stage to edit its enemy level or apply one level to every stage. |
| **[Towers](docs/dashboard.md#towers)** | Preview rewards and change or restore enemy levels (1–180) per floor or tower across Normal, Heavenhold, Horizon and Hero Towers. Try [custom bosses on Normal Tower floor 40](docs/dashboard.md#custom-bosses-on-normal-tower-floor-40). |
| **[Orbital Lift](docs/dashboard.md#orbital-lift)** | Edit formations, enemy levels and eligible elite modifiers across Tetis (1–1,000) and Colony (1,001–1,500). Try experimental Colony bosses, restore individual boards or set the next playable floor. |
| **[Tetis](docs/dashboard.md#tetis)** | Edit cleared floors across the three chapters. Manage Guardian Tactic training and specialties in seasons 2 and 3, along with the spell and artifact loadout. |

**In-game presets.** Manage teams in Guardian Tales. All towers share six slots. Orbital Lift, Resource Dungeons and Event Rift each have separate lists. Normal Expedition’s **Change Order** moves the three parties with their gear. [Preset controls](docs/dashboard.md#in-game-presets) · [Slot counts by mode](docs/reference-data.md#preset-slots-and-ordering)

Season choices and enemy overrides live with the reference data. Colosseum defenses, Orbital Lift progress and Tetis account edits live in the working save. Follow each tab’s reload instructions. [Practice controls and CLI commands](docs/dashboard.md#game-modes)

## Set up an imported account

The documented setup uses Windows, Python 3.11+, Git, OpenSSL and a dedicated MuMu Player 12 instance running Android 12. The source checkout contains the server and dashboard. Supply the matching APK and splits, a prepared content pack, and your own private save separately. The backend uses the Python standard library. The standalone dashboard installs its optional artwork and name readers on first use when needed. [Windows and PyCharm setup](docs/pycharm.md)

### 1. Prepare the checkout and content

In PowerShell, clone the project and create a virtual environment. Run the remaining commands from this repository root.

```powershell
git clone https://github.com/yagoaresarmesto/saveheavenhold.git
cd saveheavenhold
py -3.11 -m venv .venv
```

Place `content-manifest.json` and all ZIP parts from the same pack in `local/downloads/`. Leave the parts compressed. Import into a new or empty output directory, then check the result.

```powershell
.\.venv\Scripts\python.exe -m guardian_tales content import --manifest local/downloads/content-manifest.json --output local/client-data
.\.venv\Scripts\python.exe -m guardian_tales content check --data-dir local/client-data
```

Use a pack that matches the game build. The number of files depends on the pack. A successful integrity check covers the files listed in its manifest. Some packs omit optional gameplay catalogs. [File placement and verification](docs/offline-content.md)

### 2. Restore the account before the first backend start

Keep your original backup. An empty state directory starts a new account. Choose the instructions for your save format.

**SQLite backup.** With the backend stopped, extract your save ZIP or place the complete `server.sqlite3` in `import/`. Copy it into the working state directory. This command refuses to overwrite an existing save.

```powershell
New-Item -ItemType Directory -Path .\local\state -Force | Out-Null
[System.IO.File]::Copy((Resolve-Path -LiteralPath '.\import\server.sqlite3').Path, (Join-Path $PWD.Path 'local\state\server.sqlite3'), $false)
```

**Account-snapshot JSON.** Inspect the snapshot and import it into an empty state directory.

```powershell
.\.venv\Scripts\python.exe -m guardian_tales snapshot inspect --input .\import\account-snapshot.json
.\.venv\Scripts\python.exe -m guardian_tales snapshot import --input .\import\account-snapshot.json --data-dir .\local\state
```

The working database stays on the PC. If you choose a different state or reference directory, pass the same paths to the backend and standalone dashboard. [SQLite restore](docs/official-save-experiment.md#restore-an-existing-local-account-into-a-clean-client) · [JSON snapshot import](docs/official-save-experiment.md#inspect-and-import-a-snapshot)

### 3. Start the local game

Generate the client certificates from the checkout on first setup.

```powershell
.\.venv\Scripts\python.exe -m guardian_tales client-cert
```

The backend checks the server certificate at startup and renews it when less than 48 hours remain or it has expired. Open **Services** for the server and CA expiration dates in your local time zone. [Replace an expiring CA](docs/mumu-client.md#replace-an-expiring-or-expired-ca)

Start the **game backend** and **resource CDN** in separate PowerShell terminals. Keep both running during play.

The backend reuses prepared game data across restarts. The first load builds the cache automatically. [Static data cache and optional LZ4 support](docs/architecture.md#static-data-after-a-restart)

```powershell
# Terminal 1
.\.venv\Scripts\python.exe -m guardian_tales serve --data-dir local/state --cert-dir local/client-tls --reference-dir local/client-data/reference
```

```powershell
# Terminal 2
.\.venv\Scripts\python.exe -m guardian_tales assets --resource-root local/client-data/resources/files --reference-dir local/client-data/reference --port 18081 --journal local/cdn-requests.jsonl
```

Check the [backend health response](http://127.0.0.1:17657/health) and the [CDN resource index](http://127.0.0.1:18081/Android.index). In a third terminal, follow the MuMu guide’s routing check and play-session commands with your instance’s index and name. **Append `--cdn-port 18081` to both commands** for the CDN above. For 3.58, also pass `--client-version 3.58.0` to both. Wait for **BRIDGE READY**, open Guardian Tales, and choose **Login as Guest** to load the restored account. Verify that the lobby shows the roster you expected. [MuMu play-session guide](docs/mumu-client.md#4-run-a-short-routing-check-then-the-play-session)

To finish, stop the bridge first with **Ctrl+C** and wait for **BRIDGE INACTIVE**. Then stop the other services. Stop the backend before making a plain file copy of `local/state/server.sqlite3`. [Shutdown and restoration](docs/mumu-client.md#5-stop-and-restore)

With the supported content pack, the local lobby automatically displays your active game mode settings. Existing installations can update the project, restart the backend and local CDN, and reopen the game. See [local lobby notice](docs/client-integration.md#local-lobby-notice) for artwork and overrides.

On Apple Silicon, the [Guardian Tales - Local Launcher for macOS](experiments/macos-launcher/README.md) runs the imported account with the stock APK on a dedicated, rooted MuMuPlayer Pro Android 12 instance. The [Mac emulator connectivity check](docs/macos-bridge.md) also supports loopback forwarding for clients configured for localhost.

## Current scope

| Area | Evidence and limits |
| --- | --- |
| Android client | Players have reached the local lobby with restored accounts. In-game checks include summons, Raid and DKA combat, selected Guild War practice paths and a battle in Old Kamazone rotation 40. [Verification notes](docs/status.md) |
| Campaign | Host checks cover 39 chapter variants and entry and return for all 412 stages. Android checks include the Inn clear and a stage on a completed Normal World 22 save. A full fresh Android playthrough remains unverified. |
| Standalone stories | Backend checks cover 95 stages across Side Stories, Bridge Story, Short Stories, Memorials and challenges. Android playthroughs remain unverified. [Setup](docs/reference-data.md#standalone-stories) |
| Hero and equipment changes | The backend supports [hero evolution](docs/reference-data.md#hero-evolution), [awakening](docs/reference-data.md#hero-awakening), [equipment changes](docs/reference-data.md#hero-equipment-changes) and [relic jewel sockets](docs/reference-data.md#opening-a-relic-jewel-socket) with matching data. Combat effects above the normal range for custom relics still need in-game verification. |
| Guild | Imported members can open Guild Information. A read-only **Local master** fills the missing master role in partial rosters. It gives no extra permissions. |
| Co-op Expedition | [Private rooms](docs/coop-expedition-private-room.md) support role and preset changes. An opt-in trial lets the host practice solo. This mode has separate teams from normal Expedition. |
| Practice and online services | Practice in Raid, DKA, Guild Wars, Solo Expedition and Colosseum grants no battle rewards. [Arena](docs/arena-bot-practice.md) and [Death Match](docs/death-match-practice.md) support local bot practice. Some social and event screens show empty local data. Official multiplayer, purchases and competitive settlement remain outside the local server. |

For repeatable campaign testing, `campaign preview` shows the changes in memory and `campaign complete` backs up and prepares a local test save. Use a separate empty state directory for a fresh guest. [Campaign coverage and commands](docs/reference-data.md#main-story-and-completed-campaign-testing) · [Clean-client observations](docs/official-save-experiment.md#restore-an-existing-local-account-into-a-clean-client) · [Verification log](docs/status.md)

## Further reading

Start with the [documentation index](docs/README.md) to find a task, troubleshoot a setup or check what has been verified.

- **Playing and administration** — [Dashboard guide](docs/dashboard.md), [server options](docs/setup.md), [reference data and game mechanics](docs/reference-data.md), [local administration](docs/administration.md).
- **Optional experiments** — [Classic Co-op Defense](docs/reference-data.md#classic-co-op-defense-trial), [Head Hunter](docs/head-hunter.md), [fixed-stat test items](docs/test-items.md).
- **Development** — [Source-only demo](docs/setup.md#run-the-synthetic-demo), [architecture](docs/architecture.md), [protocol](docs/protocol.md), [test groups](tests/README.md), [development checks](docs/development.md) and [CI](https://github.com/yagoaresarmesto/saveheavenhold/actions/workflows/ci.yml).

## License

The project’s original code and documentation use the Apache 2.0 license. Guardian Tales and its assets belong to their respective rights holders. This is an independent project. [License](LICENSE) · [Notice](NOTICE) · [Game content notice](docs/content-notice.md)
