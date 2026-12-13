# Documentation

[Project overview](../README.md) · [Release history](https://github.com/yagoaresarmesto/saveheavenhold/releases) · [What has been verified](status.md#december-2026-update)

## Play and manage a save

| I want to… | Start here |
| --- | --- |
| Install or update the launcher | [Windows x64](windows-launcher-preview.md) · [macOS on Apple Silicon](../experiments/macos-launcher/README.md) |
| Use the panel without an emulator | Select **Server only** in the launcher, start the session and [open the dashboard](dashboard.md). |
| Manage a roster and inventory | [Heroes](dashboard.md#heroes) · [Equipment and custom relics](dashboard.md#equipment-and-relics) · [Cards](dashboard.md#card) · [Costumes](dashboard.md#costume) · [Merch](dashboard.md#merch) · [Balances and Mastery](dashboard.md#account-consumables-and-mastery) |
| Set up a practice session | [Raid and DKA](dashboard.md#raid-and-dungeon-kingdom-arena) · [Guild Wars](dashboard.md#guild-wars) · [Meteor Excavation](dashboard.md#meteor-excavation) · [Kama-ZONE](dashboard.md#kama-zone) · [Expedition](dashboard.md#expedition) |
| Change floors or teams | [Towers](dashboard.md#towers) · [Orbital Lift](dashboard.md#orbital-lift) · [Tetis](dashboard.md#tetis) · [In-game presets](dashboard.md#in-game-presets) |
| Try a private Co-op Expedition room | [Room setup and solo practice](coop-expedition-private-room.md) |
| Move a save or change Android versions | [Backups and updates](../README.md#backups-and-updates) · [Restore SQLite or import a snapshot from source](../README.md#2-restore-the-account-before-the-first-backend-start) |

## Run from source

Start with the [imported-account walkthrough](../README.md#set-up-an-imported-account) or [PyCharm on Windows](pycharm.md). To try the server without a game installation, use the [synthetic demo](setup.md#run-the-synthetic-demo).

- **Content and connection.** [Import a prepared pack](offline-content.md), [check client compatibility](client-integration.md#client-version-and-content-compatibility) and [connect MuMu on Windows](mumu-client.md).
- **Troubleshooting.** [Check paths and missing catalogs](pycharm.md#when-the-launcher-works-but-pycharm-does-not), [review services and artwork](dashboard.md#services-and-artwork) or [replace an expired development CA](mumu-client.md#replace-an-expiring-or-expired-ca).
- **Test accounts.** [Campaign and standalone stories](reference-data.md#main-story-and-completed-campaign-testing) · [Local administration](administration.md) · [Import observations](official-save-experiment.md)

## Develop and verify

[Architecture](architecture.md) · [Protocol](protocol.md) · [Gameplay catalogs and mode settings](reference-data.md) · [Route audit](reference/route-coverage.md) · [Test groups](../tests/README.md) · [Development and CI](development.md) · [Content notice](content-notice.md)
