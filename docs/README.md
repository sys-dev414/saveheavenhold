# Documentation

[Project overview](../README.md) · [Release history](https://github.com/yagoaresarmesto/saveheavenhold/releases) · [What has been verified](status.md#december-2026-update)

## Play and manage a save

| I want to… | Start here |
| --- | --- |
| Install or update the launcher | [Windows x64](windows-launcher-preview.md) · [macOS on Apple Silicon](../experiments/macos-launcher/README.md) |
| Use the panel without an emulator | Select **Server only** in the launcher, start the session and [open the dashboard](dashboard.md). |
| Manage a roster and inventory | [Heroes](dashboard.md#heroes) · [Equipment and relics](dashboard.md#equipment-and-relics) · [Cards](dashboard.md#card) · [Costumes](dashboard.md#costume) · [Merch](dashboard.md#merch) |
| Customize an account | [Portraits, frames and badges](profile-decoration.md#choose-a-portrait-frame-or-badge) · [Balances and materials](dashboard.md#account-consumables-and-mastery) · [Guardian Mastery planner](dashboard.md#planning-a-mastery-allocation) |
| Try experimental items or heroes | [Custom weapons](dashboard.md#custom-weapons) · [Experimental roster](dashboard.md#heroes) · [What removal clears](dashboard.md#removing-experimental-content) |
| Set up a practice session | [Raid and DKA](dashboard.md#raid-and-dungeon-kingdom-arena) · [Guild Wars](dashboard.md#guild-wars) · [Meteor Excavation](dashboard.md#meteor-excavation) · [Kama-ZONE](dashboard.md#kama-zone) · [Expedition](dashboard.md#expedition) |
| Compare teams and positions | [Colosseum defenses](dashboard.md#colosseum) · [Save a variation](dashboard.md#compare-two-defenses) · [Arena bots](arena-bot-practice.md) · [Death Match bots](death-match-practice.md) |
| Try a custom boss | [Normal Tower floor 40](dashboard.md#custom-bosses-on-normal-tower-floor-40) · [Orbital Lift and Colony](dashboard.md#orbital-lift) · [Custom Raid](custom-raid.md) |
| Change floors or teams | [Towers](dashboard.md#towers) · [Tetis](dashboard.md#tetis) · [In-game presets](dashboard.md#in-game-presets) |
| Try a private Co-op Expedition room | [Room setup and solo practice](coop-expedition-private-room.md) |
| Move a save or change Android versions | [Backups and updates](../README.md#backups-and-updates) · [Restore SQLite or import a snapshot from source](../README.md#2-restore-the-account-before-the-first-backend-start) |

## Run from source

Start with the [imported-account walkthrough](../README.md#set-up-an-imported-account) or [PyCharm on Windows](pycharm.md). To try the server without a game installation, use the [synthetic demo](setup.md#run-the-synthetic-demo).

- **Content and connection.** [Import a prepared pack](offline-content.md), [check client compatibility](client-integration.md#client-version-and-content-compatibility) and [connect MuMu on Windows](mumu-client.md).
- **Troubleshooting.** [Check paths and missing catalogs](pycharm.md#when-the-launcher-works-but-pycharm-does-not), [review services and artwork](dashboard.md#services-and-artwork) or [replace an expired development CA](mumu-client.md#replace-an-expiring-or-expired-ca).
- **Test accounts.** [Campaign and standalone stories](reference-data.md#main-story-and-completed-campaign-testing) · [Local administration](administration.md) · [Import observations](official-save-experiment.md)

## Develop and verify

[Architecture](architecture.md) · [Protocol](protocol.md) · [Gameplay catalogs and mode settings](reference-data.md) · [Route audit](reference/route-coverage.md) · [Test groups](../tests/README.md) · [Development and CI](development.md) · [Content notice](content-notice.md)

[Publish a launcher](development.md#launcher-releases) · [Windows packaging](windows-launcher-preview.md#building-and-publishing) · [macOS packaging](../experiments/macos-launcher/README.md#build-and-verification) · [Checklist for a new Android client](game-update-prompt.md)
