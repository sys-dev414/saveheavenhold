# Connecting a test client

For routine play use the [Windows](windows-launcher-preview.md) or [macOS](../experiments/macos-launcher/README.md) launcher. Supply your own game files and a dedicated Android instance. For a Windows source checkout, [import matching content](offline-content.md) and follow the [MuMu bridge guide](mumu-client.md).

This page explains client compatibility and preserves observations from the original test environment. See the [verification log](status.md) for subsequent checks.

## Local lobby notice

The game mode summary is enabled by default with the matching content
pack. For an existing setup, update the project, restart the local backend and
CDN processes, then fully reopen the game and enter the local lobby. The existing
content pack and save are sufficient. On login, the backend reads the applied
mode selections and the local save, then publishes a read-only snapshot.
The banner identifies the region and version and summarizes the ten game
modes. Changes to the snapshot, design revision or detected artwork packages
give the banner a new URL. **Move** opens an English, read-only view of the
same snapshot. It works offline without JavaScript or a running web panel.

- Raid lists the bosses, elements, ATK and JP variants. DKA shows the selected
  day, slime weaknesses and any personal record for that rotation and day.
- Colosseum shows practice defenses and repeated slots. Guild Wars shows the
  practice phase. Meteor Excavation shows the season and, for a manually
  activated event, time remaining when the snapshot was taken.
- Kama-ZONE shows the calendar and benefits. Expedition groups stage overrides
  by area. Towers lists edited levels and the Normal Tower floor 40 boss.
- Orbital Lift shows the next floor's level and formation. Tetis separates
  loadout, progress and specialties.
- With a local profile, **Account** summarizes Guardian level, hero and equipment
  counts, Mastery investment, custom collection bonuses and experimental items.

The standard Python installation can serve the summary as a text banner.
With Pillow (the `lobby-notice` extra), the optional `panel-art` extra and matching content,
the banner reuses the web panel's local illustrations. DKA shows the slime for
the selected day, Kama-ZONE uses the season artwork when available, and Guild
Wars uses the saved phase icon. Expedition shows its district map, Orbital
Lift switches to the descent scenery at floor 1001, and Tetis uses the
skill-tree backdrop. The client downloads one composed PNG. Missing artwork
leaves the mode's settings readable.
Existing custom images and explicit disable settings take precedence. To disable
the default, create `lobby_notice.json` in the active reference directory with
`{"enabled": false, "mode": "settings", "generation": 3}`. If it already exists,
set `enabled` to `false` and increase its generation.

The local notice is optional at sign-in. If the generated history in
`lobby_notice_snapshots.json` is damaged, the backend saves the original bytes
in a sibling `.bak` file before rebuilding the history. It keeps a valid previous
link when possible. A malformed `lobby_notice.json` stays in place. Correct it
and reopen the game to restore your chosen notice. If the backend cannot safely
read, back up or publish the notice, or the selected PNG is missing or truncated,
it skips the local notice and leaves the other static data checks in effect.
The CDN only reads the published files. The launcher preserves numbered custom
PNGs and these backups with the settings for the matching static data.

The test backend can show a local PNG in the native lobby notice window. Place
`lobby_notice_1.png` in the active reference directory, then create
`lobby_notice.json` there with `{"enabled": true, "generation": 1}`. The standard
local CDN uses the same reference directory. All client languages use this image,
so put the desired message directly on the banner. Fully reopen the game and
enter the lobby to see it. On Android 3.57.0, the English test image
**This is a test** appeared over the lobby with the native close button and
the option to hide the notice for the day.

To remove the notice, set `{"enabled": false, "generation": 2}` and reopen the
game. Increase the generation on each change so the client refreshes its catalog.
When enabling a new image, use the matching filename, such as
`lobby_notice_3.png`. To switch from a custom image to the live summary, set
`enabled` to `true`, set `mode` to `"settings"`, and increase the generation.
The notice has no rewards.

## Client version and content compatibility

The Android app renders the game and sends platform and game requests. Starting the Python server alone leaves the app’s network configuration unchanged.

| Global Google Play EU client | Android build | Platform version | Windows bridge option |
| --- | ---: | --- | --- |
| 3.57.0 | 431 | `v3.57.0` | `--client-version 3.57.0` (default) |
| 3.58.0 | 433 | `v3.58.0` | `--client-version 3.58.0` |

Both use `com.kakaogames.gdts`, `Market=googleplay` and `AppId=422316`.
The game handshake carries the version without the leading `v`, padded to
16 bytes. Match the base APK, required splits, bootstrap tables and resources.
Downloadable data can have its own revision even within a client version.
The [3.57.0 packet notes](protocol.md) describe the original observations.

Use **Change game files** in the launcher to switch builds. For a prepared pack,
keep `content-manifest.json` alongside the imported `reference/` and `resources/`
directories. Older unversioned content directories default to 3.57.0. Other
regional builds and distribution channels remain unverified.

## Requirements for an APK experiment

Use a dedicated instance with one of the supported clients and matching resources. Check each requirement before connecting.

1. Platform HTTPS requests reach the local platform service on port 10500.
2. Binary game requests reach port 10100.
3. Advertised CDN URLs resolve to the local read-only resource server on 18080.
4. The client trusts the certificate presented for the hostnames it actually uses.
5. Compatible bootstrap response bodies and resource manifests are available.
6. An offline experiment blocks the instance's non-local network traffic before
   the game starts, while retaining its management channel.

Inside Android, `127.0.0.1` means Android itself, not the Windows host. A bridge
such as an explicitly configured ADB reverse mapping or an Android-local service
is needed for host services. ADB forwarding alone does not establish TLS trust or
change the hostnames used by the client.

The [synthetic demo](setup.md#run-the-synthetic-demo) certificate covers
`localhost` and `127.0.0.1`. Generate [client certificates](mumu-client.md#2-generate-the-apk-certificate) for the actual game hostnames when using MuMu.

## Prepared Windows/MuMu test

The existing private workspace used a dedicated MuMu clone, transient hostname
and Android trust overlays, and reversible egress rules. Its earlier prepared
client reused a local SDK guest cache; the later clean-client experiment created
a new guest through the local platform service without importing that cache.
The binary/HTTPS backend ran in a prepared Python rootfs **inside Android**. The
read-only resource CDN ran on Windows and reached Android through ADB reverse.

This arrangement was necessary on that machine because Windows TLS inspection
substituted the server certificate. Antivirus settings and Windows trust were
not changed. The disposable clone's original hosts, trust listing, SDK cache,
preferences and network rules were verified on restoration; root was disabled
and the clone shut down. The normal emulator instance was not used.

The public [Windows bridge](mumu-client.md) runs the backend on the host. The private rootfs described above is unnecessary for that setup.

## Earlier Android 3.57.0 playthrough

These observations document the earlier **3.57.0** test. For later features and their verification status, see [current scope](../README.md#current-scope).

A newly installed client also requests `/static-data/device-specific-settings`
before sign-in. The local response provides no hardware-specific audio override,
so the native client uses its built-in DSP fallback. This needs no external
catalog and does not create gameplay progress.

The earlier prepared client already had its static tables and downloaded content. A captured checksum-only
`/static-data/get` response does not supply those tables to a new client. Fresh
setups need a complete matching initial table response in addition to the CDN
resources; copying only that earlier response is insufficient. See the
[clean installation findings](status.md#clean-installation-experiment).

With the complete matching external inputs supplied, the separate clean-client
experiment has now passed local guest access, initial resource download and
extraction, and user-confirmed prologue completion with one saved character.
This establishes that path in the prepared clean laboratory. The [archived pack](offline-content.md#what-this-release-preserves) documents the data used in that check.

With the compatible private inputs and routing, the observed sequence is local
guest access, prologue, saved character, lobby, and world map. On a new account,
explicitly select a personality as well as the avatar and name. The game creates
its temporary prologue party; the backend saves the selected knight at completion.

The first story phase, Inn, can be unlocked, entered and cleared through its main
exit. Quest checkpoints, purple coins, named pickups, the glove chest and the
50-gem first-clear reward persist. The APK returned to the world map and reopened
the saved account after restart. The initial knight level 1-to-2 tutorial also
works for its observed 37-experience cost. With the matching external training
catalog, later knight level-ups and multi-level spending also work; the APK
accepted subsequent costs of 74, 111 and 559 experience. The mission book accepts the beginner
rewards for Inn and knight level 2. Optional collectibles, later phases,
general hero training and other progression remain unfinished. Unsupported game operations can
produce the client's connection-lost dialog. See [status](status.md) for the
precise verified scope.

The optional story-entry catalog prepares passage 110011001 (`passage_1_1`), the
loaded map's immediate destination after Inn, and main stage 100010002. Their
first entries cost 10 and 15 stamina respectively; subsequent entries are free.
Both currently require Inn's saved clear flag. Charged and reserve stamina both
count toward entry, including when charged stamina is zero. Return to the lobby
and reopen Adventure after updating the backend so chapter progress refreshes
the map. The APK has entered the passage and saved its 10-stamina unlock.
The optional monster catalog prepares reports for its nine named enemies.
The APK accepted the observed passage encounters. An optional completion catalog
prepares its clear exit after the seven reported enemies, preserving rewards and
quest progress. The APK accepted the clear retry and the passage's cleared flag
is saved. The second main phase's clear path is not yet verified; additional
passage grade rewards remain pending.

The discovered side map `substage_1_5` is a separate stage, 110010005. Its prepared
entry costs 10 stamina once and requires the saved discovery flag. Chapter reads
initialize progress for discovered stages even without an entry catalog, so
opening their entry screens does not receive a null progress object. The native
entry-screen load previously failed on that missing object. If that screen has
already stalled, reopen the game to rebuild its UI state. Side-stage gameplay
and completion are still unfinished.

The subsequent Use 10 Stamina beginner reward and first Collect 1 Heroes
challenge reward also passed their APK retries. Later challenge steps and other
mission groups remain unfinished; see the status record for the exact scope.

Summons entry supplies an empty catalog by default. The optional hero-selection
catalog supplies valid candidates and matching entry/catalog checksums. The APK
loaded this list and registered five wishlist heroes. Only the wishlist and shop
revision changed; its 1,000,400 gems and remaining profile were retained. If an
earlier empty list produced the invalid `-1` placeholder, reopen the game after
installing the catalog to discard that pending request.

The automatic pickup-ticket exchange check supports empty saved event-coupon
maps while preserving inventory tickets. With an explicit local draw catalog,
one/ten hero draws can spend free gems (cost type 0), ordinary controllers (3)
or selectable controllers (5). The APK completed two ten-draw controller batches
and one ten-draw gem batch, retaining the resulting heroes and rewards. The
subsequent four single draws used type 5 and also succeeded.
Reconnect reuses frozen results without a second charge. Probabilities are local
configuration; official promotions, pity, paid events, weapon selection/draws
and general hero training remain unfinished.

Passive help acknowledgments now use the pinned 32-popup allowlist, including
summons help 1003. The post-Inn world-map acknowledgment 2019 requires the saved
clear flag; its retry is tracked in the verification status. These flags do not
unlock or implement the corresponding game systems.
