# Using the local dashboard

The dashboard has two sections, **Inventory** and **Game modes**. Both use the working save and reference catalogs configured for that session.

[Inventory](#inventory) · [Custom weapons](#custom-weapons) · [Removal guide](#removing-experimental-content) · [Game modes](#game-modes) · [Presets](#in-game-presets) · [Colosseum](#colosseum) · [Services](#services-and-artwork)

- **Launcher.** Start a local session and click **Open web panel**. Choose **Server only** to work without MuMu. Use the launcher’s link because it selects the session ports.
- **Source.** By default the [backend dashboard](http://127.0.0.1:17658/) opens on Raid and the [standalone dashboard](http://127.0.0.1:17661/) opens on Equipment. Use the same save and catalog paths for both. [First-time setup](../README.md#set-up-an-imported-account)

## Navigation and feedback

**Game modes** and **Inventory** remember their last tab within the current browser tab. Use the arrows or swipe to scroll the navigation on narrow screens. The indicator next to **Services** reports the game backend state. Inventory editing still depends on the save access notice in each editor.

After switching between Global and KR or restarting the dashboard, reload any open tabs before saving. An older tab shows a warning and cannot apply edits or control the new session. Check the active region first. Reloading discards unsaved edits. Stopping just the game backend to edit Inventory keeps the dashboard session open.

Use **Compact** beside **Services** to fit more items on screen. Select it again to return to the normal layout. Hover over an inventory item or focus it with the keyboard to read its details. Edited equipment options, relic slots and mastery levels are highlighted until you apply or undo the changes.

The browser remembers the layout and list filters separately for each dashboard address. Inventory links with a selection or filters take precedence. Clear a search with **×**. In Colosseum, hero, card and relic filters are independent. Weapon searches start fresh for each hero.

An amber dot on the active tab marks pending edits. Following a dashboard link prompts you to discard those changes or cancel. Refreshing or closing the page uses the browser's own warning where supported. Drafts are not saved automatically. Successful actions show a brief notification. Dismiss errors with **×**.

The same prompt protects a pending level when you switch floors, towers or views in **Towers**, or change districts or stages in **Expedition**. It also appears before switching between individual and global edits or reloading saved progress in **Tetis**. Choose **Cancel** to keep editing the current selection.

## Inventory

If you use the launcher, open **Inventory** in its web panel. For a standalone panel from source, run this command from the repository root after setting up the save and content.

```powershell
.\.venv\Scripts\python.exe -m guardian_tales inventory-panel --open
```

The defaults are `local/state` for the database and `local/client-data/reference` for the catalog. Use `--data-dir` and `--reference-dir` when your backend uses other paths. Running the command again for the same save and port opens the existing dashboard.

1. Browse your roster or inventory and select a hero, item or balance.
2. Before saving, close Guardian Tales. In the dashboard, choose **Services → Game backend → Stop**. Saving becomes available once the backend releases the save.
3. Review the change and confirm it. Inventory edits write directly to the working database. **Equipment preview** is available for trying item locks on a temporary copy. **End preview** discards that copy.
4. Choose **Services → Game backend → Restart**, then reopen the game.

### Heroes

Search the roster by name or ID, or combine the element, star count and **Upgrades available** filters. The star buttons count the heroes matching the other filters. Each card shows the hero’s current sprite and stars. The bronze, silver-blue and gold bands distinguish ordinary rarities. Green marks Ascended heroes at five or six stars, red marks regular Myth heroes, and violet identifies collaboration heroes.

- **Add hero** opens the missing-hero catalog. Search by name or catalog ID, select a card and confirm to recruit at level 1 in the original form. Owning any evolution of that hero excludes the entire line. Owning either Knight excludes the other Knight, and owning Fei or Mei excludes the other martial artist. The server repeats these checks when it saves.
- **Experimental** has filters for **All**, **Heroes** and **Raid bosses**. Search by name or ID. Select one entry and confirm to recruit at level 1 with no equipment. The five special heroes are Knight Zaco, Slime Knight, Succubus Researcher, Super Gnome and Mystery Cyborg. Names may be placeholders and upgrades can be limited. Try a copy of your save first.
- **Mystery Cyborg** joins in the 5★ form at level 1. Equip a rifle and use the existing Awakening tree. The local backend enables the five linked forms in its response only while the 5★ hero is on the roster. Removing the hero restores the regular response on the next login. No game files need editing. The 5★ form and Awakening were observed in a Global 3.58.0 client test.
- **Raid bosses** offers one entry per supported family. The Global 3.58.0 catalog has 30, including Boss Portrait (Founder Elphaba). The server uses installed models and AI with Boss Portrait's base hero stats. Only recruited bosses are enabled in the login response. The installed files stay unchanged. Remove any unavailable boss before playing after a catalog change.
- Select an owned boss and filter **All types** to choose a staff, one-handed sword, two-handed sword, rifle, bow, basket, gauntlet or claw. Backend checks covered saving and removing all eight types on all 30 bosses. Presets store their own gear. Combat, animations and damage with other weapon types remain unverified.
- Local client tests with staves included Boss Portrait, Cyborg Erina, Returned Harvester and Lava Slime King. Harvester had problems in combat. Boss Portrait dealt damage as a teammate with Fail-not. As leader it could use the weapon skill but had no basic attack. The weapon may be invisible.
- Select an owned experimental hero to manage their **main weapon**. Close the game and stop the backend before saving. Search compatible copies by name, type or ID. Select a copy and click **Equip** to replace the current weapon, or use **Unequip** to clear the slot. Both actions keep the items in inventory. The panel hides copies with pending option changes, no positive damage or conflicting slots.
- **Knight Zaco → Shield** unlocks when he has a one-handed sword. Select an owned shield with positive defense. You can change swords while keeping the shield. To use a different weapon type or leave his main hand empty, first select **Shield → Unequip**.
- **Include equipped** shows eligible copies worn by other heroes. Confirming a transfer clears only the previous wearer's corresponding slot. A main weapon cannot be transferred away while the wearer has a second slot occupied. Saved presets stay unchanged. These checks cover saved equipment. Combat and animations still depend on the game client.
- **Remove bosses** targets all owned Raid bosses, including Boss Portrait. **Remove all** in the All view targets the entire experimental roster. Individual and group removals show which heroes and complete saved presets will be deleted. A shared preset is removed once, including its other members’ loadouts. Matching mode selections are cleared. Co-op Expedition keeps its fixed slots and clears affected slots. Other heroes and all equipment stay in inventory. Removed heroes lose their progress without a refund.
- Clear any active party, representative, defense, Training Room or village assignments first. The backend checks the roster and linked presets again when saving. If anything blocks the operation, no heroes or presets are removed.
- If a filter, sort or page change hides the selected hero, the panel hides their details and disables upgrades and reset. Return to that hero’s page to resume editing or explicitly select a different hero.
- **Apply upgrade** changes the selected progression step. **Max hero** applies every eligible step together, including Ascension or Myth where available. Both respect story progress, the Training Room, the hero’s level cap and its awakening tree. They spend no materials.
- **Hero Reset** previews the selected hero at level 1. It clears limit breaks, blessing and awakening. Unique heroes return to their original rarity. Story and Normal heroes keep ordinary evolutions, with Ascended and Myth forms returning to five stars. Equipment stays assigned. Reset is free and grants no material refund. [Hero Reset rules](reference-data.md#hero-reset)

### Equipment and Relics

| To | In the editor |
| --- | --- |
| Add equipment | Choose **Add equipment**. Filter by type or stars (1★–6★), or search by item, exclusive hero or catalog ID. **Collaboration weapons** includes the collaboration weapons and their linked EU evolutions, including Myth where available. **Add to inventory** creates one unequipped level-1 copy with that variant’s native options. |
| Hidden Equipment | Choose **Hidden Equipment** under **Equipment type**. Search by name or catalog ID and filter by **Owned** or **Missing**. Select a variant and confirm **Add to inventory** to create one unequipped copy. A **+** marks missing variants. The regular catalog excludes these entries. |
| Remove hidden equipment | Close the game and stop the game backend. In **Hidden Equipment**, select **Owned**, check the copy ID and confirm **Remove copy**. This permanently deletes just that copy, even when locked. It clears matching hero, preset and Training Room slots without granting rewards. This works from the dashboard even when the game cannot open. |
| Remove all hidden equipment | With the game and backend stopped, select **Hidden Equipment → Remove all (N)**. Check the count before confirming. This permanently deletes every owned copy in this category, including locked and filtered-out copies. It clears matching hero, preset, Colosseum defense and Training Room slots in one transaction. Other equipment, heroes and team positions stay intact. |
| Add a relic | Choose **Add relic**, then pick a Scripture, Grail, Candelabrum or Bell and its stars (1★–5★). The new copy rolls its basic options and sub-options for that variant. |
| Create a custom relic | Choose **Create custom relic**, pick one of the four 5★ families and confirm. In the new copy's **Basic options**, choose each effect and enter its percentage from the displayed minimum up to 100% in the effect's native increments. Click **Apply**. Sub-options keep their usual limits. |
| Improve options | Choose the effects and values, or use **Max selected** under **Basic options** or **Sub-options**. It raises selected, unlocked values to the displayed limit for each slot. Review the values, then click **Apply**. |
| Upgrade equipment | Set eligible limit breaks, engrave an exclusive weapon that meets its prerequisites, or tick **Raise to max level**. The preview includes story progress, selected limit breaks and engraving. **Apply** grants the necessary equipment XP and saves the changes for free. Under **Enhance**, you can also edit an owned hammer stack. |
| Lock or unlock copies | Use **Lock** or **Unlock** on one copy. For a batch, use **Select items** and optionally **Select page**. The selection carries across pages and filters. Item protection is separate from option locks. |
| Delete copies | **Delete** lists names, stars and copy IDs for review. You can omit individual copies. Ordinary deletion unequips the selected copies. A protected copy, attached jewel, preset or Training Room assignment blocks the batch. **Force delete** removes protection, clears those assignments and returns socketed jewels to inventory. The batch saves together after confirmation. |

Custom relics are marked in the web panel and travel with the exported account database. In-game option changes roll the selected group within the normal catalog range. Rerolling sub-options preserves custom basic values. Combat effects above the normal range still need confirmation in the client.

Exclusive weapons show the linked hero’s portrait. The book ribbon reports weapon knowledge and collection completion. The engraving ribbon shows the current bonus, with a rainbow star when it reaches its maximum. In the 3.57.0 EU catalog, a base level of 100 and five limit breaks bring shields and accessories to 115. With eligible engraving, a 5★ weapon reaches 130 and a 6★ weapon reaches 150.

The 40 hidden equipment variants available on Global 3.58 are experimental. Local server checks covered equipping and removing them. Combat and rendering in the game client may vary. Base stats come from the installed catalog and exclude hero bonuses and upgrades.

**Oni's Two-Handed Club** (#9020100) can interrupt Auto-Equip and leave a party preset partially equipped. The panel no longer offers it in Hidden Equipment. Existing copies stay in your save. To remove one, close the game, stop the game backend and search for `9020100` under **Equipment → All types**. Check the copy ID, then choose **Delete** and confirm. Reopen the game and run Auto-Equip again before saving the preset.

#### Custom weapons

Use **Inventory → Equipment → Custom weapon** to give an owned exclusive weapon a different appearance. The creator makes a locked copy and leaves the original intact. For example, a player confirmed that Libera with the Master Blade appearance worked in-game.

1. Close Guardian Tales and stop the game backend. Select the exact copy of the exclusive weapon to use as the base.
2. Choose a look under **Regular** or **Hidden**. Turn on **Mix types** for a different weapon class or for **Boss & NPC** and **Sprites**, whose weapon classes are unconfirmed.
3. Review the base and appearance, then choose **Create copy**. Restart the backend and reopen the game. If the original appearance is still visible, check for an equipped weapon costume. Costumes can cover the custom look.
4. To change the copy's stats, select it under **Custom Weapons**. To delete a single equipped or locked copy, choose **Delete → Force delete**.

The copy inherits the weapon type, skill, hero association, level, limit breaks, engraving and options from the base. Choosing a boss sprite does not grant the boss's weapon or attacks. Available artwork depends on the installed atlas. If a standalone sprite is missing at startup, the copy uses its original artwork. Mixed appearances can clip, disappear or animate incorrectly. In-game upgrades and special animations remain unverified.

The backend supplies the earlier rarity entries used by the Item Knowledge screen for evolved custom weapons. These entries are hidden from collection progress and add nothing to your inventory. Existing copies receive the updated definitions at login and keep their IDs. Backend tests cover the rarity links. The in-game details screen opened without errors for existing six-star copies of Fail-not, Blue Spear and Express Engine.

### Removing experimental content

[Export a save ZIP](../README.md#backups-and-updates) first. Close the game and stop the game backend. Check the names and count in the confirmation dialog. **Remove all** includes locked copies and copies hidden by filters in the selected equipment category.

| Selection | What removal changes |
| --- | --- |
| **Custom Weapons → Remove all** | Deletes the custom copies and clears their slots on heroes, presets, Colosseum defenses and in the Training Room. Original weapons and Hidden Equipment stay in the inventory. |
| **Hidden Equipment → Remove all** | Clears the same kinds of assignments for hidden equipment. Regular gear and custom weapon copies stay in the inventory. |
| **Hidden Cards** or **Hidden Costumes** | Remove one copy at a time. The editor unequips it and clears its saved preset references. |
| **Heroes → Experimental** | Review the [hero removal rules](#heroes). Removing a hero can delete complete presets that contain that hero. Equipment stays in inventory. |

### Card

**Inventory → Card** shows the available cards in a compact grid that adapts to the window width. Search by card name, equipped hero, item ID, effect or bonus value. Try `crit`, `atk`, `fire atk` or `skill dmg`. The search includes effects in the selected category, including **Hidden Cards** when selected. Use **Bonus** to narrow a broad search like `atk` to an exact effect. Choose **Owned**, **Equipped** or **Missing** to filter further. An **E** marks equipped cards. Select a card to highlight it in gold and see its larger preview, bonus and hero.

Missing cards appear in grayscale with a **+**. Select one and confirm **Add card** to add it unequipped. **Add all missing** includes every missing regular card, even outside the current filters. It skips hidden cards. Close Guardian Tales and stop the game backend before editing. The game’s collection book reads new cards during its usual inventory sync.

Choose **Hidden Cards** to browse the seven cards confirmed in game on Global 3.58. Each card requires a separate confirmation. **Remove card** unequips the selected copy from either card slot, clears its references in saved presets and removes it without granting rewards. Regular cards cannot be removed here. A card that joins the regular catalog keeps its existing copy.

### Costume

Open **Inventory → Costume** and choose **Hero Costume**, **Equipment Costume** or **Illustration Costume**. Each category shows owned and total counts. The compact grid highlights the selected outfit in gold and marks equipped outfits with **E**. Search by name, hero, equipment type or catalog ID. Select a costume to see its larger preview, compatible heroes or equipment type, and current wearer.

**Illustration Costume** lists special outfits first with coral and gold backgrounds. Standard illustration outfits have violet and pink backgrounds. Both use the game's diamond pattern. The installed catalog's `IsSpecial` flag determines the colors.

Use **Missing** to find grayscale entries marked **+**. With the game backend stopped, confirm **Add costume** for one outfit or **Add all missing** for the selected category, including entries outside the current search and filters. New costumes are unequipped. The collection book checks the installed client version when determining which items and sets are available.

**Hidden Costumes** lists experimental outfits outside the current Global release. The panel checks a reviewed list against the installed catalog, target and local artwork. A player confirmed that all 11 hero outfits and the Tea Cup gauntlet worked in the 3.58 Global client. Support can vary by client and game mode.

Select one outfit and confirm **Add costume** to save an unequipped copy. Bulk actions never include hidden outfits. To undo an addition, select the owned outfit and confirm **Remove costume**. The panel unequips it, clears its references in saved presets and removes the copy without granting rewards. You can do this even if its artwork is missing. When an outfit becomes available in the regular catalog, the same copy appears in its normal category and the removal button disappears. These edits change only the local save.

### Merch

The star count shows the current evolution. Merch with an original grade of 1★, 2★ or 3★ keeps its silver, blue or copper stars and matching band through every evolution.

Choose **Add merch**, select a catalog variant and press **Add to inventory** for a level-1 copy at the selected rarity. Select an owned copy and choose **Max merch** to apply its full evolution and level in one step. The inspector shows the maximum for that family. Both actions are free. Equipped and locked copies retain their assignments and protection.

Use **Select items** to mark individual merch copies across pages and filters, or **Select page** to mark a whole page. Choose **Lock**, **Unlock** or **Delete** for the selection. Review the copy IDs before confirming deletion. **Force delete** also clears locks and any preset or Training Room assignments on those copies.

### Account, Consumables and Mastery

- In **Account**, choose **Review changes** to compare saved and proposed values, including edits hidden by filters or collapsed sections. You can review a draft in read-only mode. Choose **Back to editing** to keep working or **Apply** to save all valid changes together with the game and backend stopped.
- Open **Account → Profile appearance → Portraits** to preview a hero with your selected frame. The current hero appears first. Search your owned roster by name or inventory ID and choose **Use portrait**. This changes your representative hero after you apply the draft and leaves teams, costumes and equipment intact. Experimental heroes and enemies are excluded.
- Under **Frames**, search by name or ID, or filter to **Missing only**. **Use frame** equips an owned design. **Add & equip** adds one missing frame and equips it. Choose **None** and **Clear frame** to remove the active frame while keeping it in inventory. The experimental **China Season Frame** (#220008, marked **CN**) requires matching local artwork. Global may show a placeholder name or display it incorrectly.
- The Account header shows the saved profile and a sample of up to three owned badges. Under **Badges**, choose **Add badge** for each missing design you want. Review the pending changes and click **Apply** with the game and backend stopped. Select the active badge in the in-game profile on each device. The client stores that choice locally, so the dashboard shows ownership only.
- **Account** edits nickname, five-character player tag, gems, gold, reserve coffee and materials. Wallet entries add the amount shown. Material entries use **Set total**. Review **After applying** before saving. Free gems, paid gems and gold each have a panel limit of 100,000,000. Reserve coffee follows the catalog cap (3,000 in the EU pack).
- **Materials** can be searched by material, hero, world or season, including rows in collapsed groups. **Hero Evolution Stones** lists stones used by playable heroes. **Hero Myth Stones** has its own hero selector, and **Purple Coins** has a world selector. Choose the corresponding “All” option to scroll the full group. Pending edits are kept as you switch filters.
- **Summoning and material limits** apply per balance. Mileage Ticket, Summon Controller and Selectable Summon Controller can each be set up to 100,000. Experience and Jewel Powder accept up to 1,000,000,000. Other editable material totals accept up to 100,000, subject to a lower catalog limit.
- **Consumables** changes the quantity on an individual owned stack. Select the item to see its allowed range.
- In **Mastery & Collections**, choose **Guardian Mastery** to plan all four classes together. Use **Warrior**, **Ranged**, **Tank** or **Support** above the skill grid to jump to the first level field for that class. Type target levels in any order. Press **Enter** to move to the next skill or **Shift+Enter** to go back. **Copy to all** repeats one class’s skill levels across all four classes.

#### Custom Collection Bonuses

Open **Inventory → Mastery & Collections → Custom Collection Bonuses** to try experimental bonuses above the usual collection limits. **Hero Collection** covers heroes and **Item Collection** covers weapons and costumes. Editing these bonuses leaves unlocked sets, rewards and Mastery points unchanged.

**The in-game Collection Book shows the original values.** Custom bonuses still apply in combat. Use the panel’s **Total** column to see the adjusted values. In Global 3.58.0 (433), separate combat tests with Amelia confirmed that both collections affected damage dealt, the starting shield based on HP and damage taken.

1. Enter extra ATK, HP or DEF for either collection. The editor allows 0 to 100 percentage points per field in steps of 0.1. For example, adding 5 to 72% gives 77%. **Combined bonuses** shows the sum of the two collections for each stat.
2. Close the game and stop the game backend before saving. Choose **Apply bonuses** and review the changes before confirming.
3. Use **Restore** on one collection or **Restore all** on both, then apply to remove the extras. Bonuses earned in the meantime stay in your save. **Discard edits** returns to the last saved values.

#### Planning a Mastery allocation

1. Type your maximum investment in **Total budget**. You can enter points directly or use `K` for thousands and `M` for millions. This includes points already invested. Leave it blank to use your current balance plus invested points.
2. Click **Generate** to replace the draft with a balanced allocation. The planner picks low-cost upgrades and favors the lowest class when costs are equal. Unspent points remain when the next eligible upgrade would exceed the budget or available points.
3. Adjust levels and check the bonuses and remaining budget. Every ten levels in the lowest class unlock another ten for each class. The panel highlights classes that need more levels. **Presets** saves named drafts and budgets in this browser. Loading one only changes the draft.
4. Review the projected balance and any refund above the credit ceiling. **Apply** requires an upgraded camp, a changed allocation within the budget, successful server validation and an unlocked save. Close the game and stop the backend before applying.

## Game modes

Use the same reference directory for the backend, dashboard and CLI selectors. Apply practice changes outside battle and follow each tab’s reload instructions. A save restore leaves reference overrides such as boss and level selections in place. The account database holds Colosseum practice defenses, Orbital Lift progress, Tetis chapter progress, training and loadouts.

### Raid and Dungeon Kingdom Arena

With matching DKA data and no saved rotation, the game follows the original schedule. Between seasons, **Auto** opens Variant 1, Day 1 for practice without rewards. **Apply selection** pins your chosen variant and day across restarts, including during a scheduled season. Fully close and reopen the game after changing the rotation or crossing a season boundary.

**DKA personal best.** Practice keeps your highest damage, the corresponding score and the team you used. You can try another team, restart the game or reapply the same selection without losing your record. Applying a different rotation or slime starts a new record, even if you switch back later. Previewing a day leaves the record intact.

**Raid.** Click a map marker or encounter card to inspect the boss and element. If the map artwork is unavailable, the panel shows the same four markers on a diagram. Choose an original season, or configure four pairs and HP per bar in **Custom lineup**. The portraits in **Active lineup** show the current bosses while you edit. Expand it to compare elements and HP. After applying a rotation, fully close and reopen the game.

**DKA preview.** Choose a variant and day to preview the slime and its weakness. The gold border follows the preview. **Saved** or **Auto** marks the active day when its variant is visible. The Space-element opponent is displayed as **Void Slime**.

```powershell
.\.venv\Scripts\python.exe -m guardian_tales raid-season list --reference-dir local/client-data/reference
.\.venv\Scripts\python.exe -m guardian_tales raid-season set 46 --reference-dir local/client-data/reference
.\.venv\Scripts\python.exe -m guardian_tales dka-season set 1 --day 1 --reference-dir local/client-data/reference
```

The installed catalog determines available Raid seasons. The CLI and dashboard share the same selections. [Custom Raid syntax and catalog](custom-raid.md) · [DKA variants and days](reference-data.md#dungeon-kingdom-arena-practice-selector)

### Guild Wars

Select a phase card to see cooperative or fortress practice. **Siege attack** selects Prep Round with no marked target, which allows entry across the castle map. **Castle 21 defense** selects one locally owned castle for defense practice. Choose the round and castle as needed. Every practice phase skips the basic course automatically. Apply the settings and reopen the game. **Disable Guild Wars** restores the parent Raid and DKA calendars. [Guild War presets, commands and prerequisites](guild-war.md#recommended-siege-practice-command)

### Meteor Excavation

Browse seasons by year and select one to see its original start date, daily missions and pickaxe rewards. Activating a season opens a seven-day window. Renewing it starts a fresh seven days. **Current calendar** shows which schedule is in effect and when a local selection expires. Use **Restore calendar** to return to the original schedule, then fully close and reopen the game after either change. The excavation scene comes from the installed game assets.

### Kama-ZONE

Choose an event season and apply or renew its calendar, or enable **Old Kamazone** for the preserved permanent rotations. Restart the backend and reopen the game after changing editions. Enter through the game’s Events card. Each edition keeps its own practice run and benefits. The mode guide covers regular battles, floor advancement, shops, shelters, events and the limits on rewards. [Season and rotation guide](kamazone.md#web-panel)

### Expedition

From **Game modes → Expedition**, click **Enable Expedition** next to the trial status
above the map. The trial is off on a fresh installation. **Disable Expedition**
keeps your saved enemy levels. Fully reopen the game to load the selected mode.

Use the Solo Expedition district map to select a gate and browse its stages. Drag or swipe to pan, use **+** to zoom and **Fit map** for the overview. Search the directory by stage name or ID to reach unexplored or event stages. **All stages** changes the full catalog even if you have filtered the list. Set a level (1–220 in the matching pack) or restore the original values. Close the game before editing, then restart the backend and reopen it. Practice entry in the game requires the trial and an unlocked stage. [Solo Expedition setup](reference-data.md#solo-expedition-practice) · [Enemy levels](reference-data.md#per-stage-enemy-levels)

### In-game presets

Manage these teams in Guardian Tales. Map settings in the dashboard leave saved teams intact. To turn a Colosseum attack preset into a separate practice defense, use the [Colosseum editor](#colosseum).

- **Towers** share six presets across Normal, Heavenhold, all elements and all heroes. Saving or selecting a team in one tower makes it available in the others. Orbital Lift has its own slots.
- **Normal Expedition** uses up to 20 presets with three teams each. Select a preset, use **Change Order** to move the three teams, then confirm. Their equipment moves with them. Reordering the list of whole presets is a separate action.
- **Resource Dungeons** share two Rift slots. **Event Rift** has one separate team. **Unexplored Expedition** has four slots for up to three heroes per team.
- **Arena** and **Death Match** each have four slots. Both need three heroes to start practice. **Guild Scarecrow** has six slots and **Colosseum attack** has 30.
- **DKA** has seven slots. Changing your team preserves your [practice record](#raid-and-dungeon-kingdom-arena).

[Preset types, slot counts and save behavior](reference-data.md#preset-slots-and-ordering)

### Towers

The tested catalog has **505 floors across 14 towers**. Editing enemy levels leaves unlocks, clears and rewards unchanged.

| Tower | Floors |
| --- | ---: |
| Normal | 50 |
| Heavenhold | 90 |
| Tower of Horizon · Basic, Earth, Fire, Light, Water | 55 each |
| Tower of Horizon · Dark | 60 |
| Hero Towers · AA72, Arabelle, Callie, Eunha, J, Kamael | 5 each |

Open **Game modes → Towers**, choose **Normal Tower**, **Heavenhold Tower**, an element under **Tower of Horizon**, or a hero under **Hero Towers**, and click a numbered pedestal on the isometric map to inspect its floor. Use the arrows, swipe across the map, or jump straight to any floor with the dropdown. The chest displays the first reward icon and quantity. Select the floor to see all its rewards. Close the game and use **Edit levels for** to select the current floor or every floor in the selected tower. Enter a level from 1 to 180, then use the **Set** button. The **Restore** button shows the original level for one floor or restores each floor to its own level in the whole-tower view. Reopen Guardian Tales to load the change. [Tower enemy levels](reference-data.md#tower-enemy-levels)

#### Custom bosses on Normal Tower floor 40

With Guardian Tales closed, select **Normal Tower → Custom**. Browse **All categories** or choose a source such as Story, Short Stories, Side Stories, Collabs, Mirror or Raid. Combine the category and element selectors with a search by name, element, phase, internal key or monster ID. Only matching variants appear in the variant selector. The counter shows matching cards. **×N** on a card means multiple records share its artwork, category and phase. Select the card and use **Variant** to choose a specific element, difficulty or season. The preview shows the monster ID that **Apply** will save.

The gallery keeps the original 75 curated encounters and discovers additional entries from the installed catalog. Discovery checks the boss name, combat class or death effect, plus mirror opponents and named encounters without a boss flag. New entries require matching text and binary rows, positive HP and attack, equipment references and a sprite reference. Known detached parts and effects are filtered out. Categories are inferred from the source records. Some enemies controlled entirely by a stage script cannot be selected separately.

The Global 3.58 catalog checked here yielded 495 cards in 15 categories covering 3,666 selectable records. These counts include seasonal variants and experimental entries. Other catalogs may differ.

To find all three story encounters, search for **Beth**. Choose **Dark Magician Beth** for phase 1. **Dragon Beth** phase 2 uses only the head, without the two separate arms. Phase 3 uses the main dragon record. Floor 40 does not run the Future Castle scripts, so the dragon forms may remain idle or prevent completion. Each choice starts a separate encounter.

Selecting a sprite previews that boss. The **Active** label shows the saved encounter until you click **Apply**. The gallery reads sprites from local bundles and falls back to elemental icons when artwork is missing. Use **Restore original boss** to bring back the original encounter. Enemy level controls in Custom apply only to floor 40. Changing or restoring levels leaves the boss selection intact. Reopen the game after saving. This setting belongs to the local server configuration and does not unlock floors or change rewards.

The experimental selector requires the matching floor and monster records. Many bosses may behave unexpectedly or have unbalanced stats on this floor. Some encounters require mechanics from their original stages and may fail to start or finish. If that happens, close the game and use **Restore original boss**. Automated tests cover the server data and independent restoration. The effect of different levels on damage and health still needs comparison in combat.

### Orbital Lift

Orbital Lift has 15 in-game team slots with the matching static data. Older data can fall back to five. Existing teams keep their IDs. Restart the backend and fully reopen the game after changing the data.

- **Explore the tower.** Scroll the Tetis shaft up from floor 1 to 1,000, or follow the Colony shaft down from 1,001 to 1,500. The arrow keys move one cabin while the tower has focus. **Go to floor** jumps to a number. **Current location** recenters on saved progress.
- **Open a formation.** Click a cabin or press Enter to load its **Enemy board**. **Back to map** centers the map on the floor open in the editor and keeps any draft changes. The board has four columns and five rows. Click a cell to choose an enemy by portrait, name, ID or element. Drag to reposition, or use **Move or swap**. The crown identifies bosses.
- On **Colony floors 1001–1500**, select a cell and open **Experimental**. Save the board and reopen the game. Restore the floor to undo its edits.
  - **#195–202** include Garam, Sandmonster, Ancient Demon, Invader Commander (Colony), Salamandra, Mad Panda Trio (Fury), Cyborg Erina and Desert Bull Worm.
  - **#203–209** include Viper Clan Leader (Raid), Minotaur (Fury), Evil Fairy, Admiral Marina, Boss Portrait, Harvester (Conquest) and Red Hood.
  - **#210–216** include Dark Magician, Empire Knight, Invader Director, Valencia, Hyunckel and both Viper Clan Executives (F and M).
  - **#217–222** include Super Invader (Guild Wars tutorial), Jerry Little Volt (Priscilla phase 2 attacks), Bunny Girl Android, Frost Queen, District Chief Herod and Rampaging Goliath.
  - **#223–234** include Carmen, Hellmaster Fibrizo, Superior Weapon, Fake Knight (2H), Banshee Flamel, Madmaxx, Cultist Priest, White Tiger, Kaden AI, Ice Lady, Nari and Warlord Mercenary Orca. Kaden AI has 100 base DEF and an unusually strong weapon. Nari has a single attack.
  - **#235–236** are Guardian Wolf and Fake Guardian (Bow).
  - Some experimental bosses may fail to spawn or attack, or prevent a fight from ending. Use **Restore original floor** to reset that floor's custom board.
  - All 42 use +0.5% armor growth per level independently of the legacy armor switch. Desert Bull Worm, Invader Director, Viper Clan Executive (F), Super Invader, Nari and Warlord Mercenary Orca keep 10 base armor defense. The others keep 20. The server creates temporary definitions only for saved placements.
  - The regular picker still offers Mad Panda Trio (#69) and Invader Commander (#72). Their experimental variants use a Fury spin and a different mortar attack, respectively. Garam and Sandmonster have been tested in-game. Combat behavior for the remaining bosses is unverified.
- **Shadow Beast** is an experimental Water boss. Search for **#193** on the enemy board. Global 3.58.0 includes this Orbital Lift entry without placing it on any original floor. The editor uses its existing combat data and elite options. In-game combat remains unverified.
- **Edit difficulty.** Apply a global enemy level, or set **Floor enemy level** for an individual floor. An explicit floor level overrides the global setting. The EU editor supports levels 1–200. A blank floor field follows the global or original level. Select an occupied cell to edit an elite modifier offered for that enemy. Moving an enemy carries its modifier.
- **Mix enemies at the same level.** In **Enemy settings**, enable **Use Colony armor growth** to give enemies from floors 1–1000 the standard Colony armor defense growth of 0.5% per level. This follows each enemy onto custom boards and preserves its base defense. The switch starts off. Turn it off to restore the original 2% growth. Close and reopen the game after toggling it so the client loads the tables served by the backend. The original APK and resource pack are used in both cases.
- **Save a board.** **Save floor** and **Restore original floor** affect the open floor. **Modified floors** lists saved overrides. Reopen the game to load them. Changing the size of the original formation or putting enemies in a record room is experimental.
- **Set next floor.** Close the game and stop the backend from the standalone dashboard. Setting 1,341 records 1,340 as cleared and leaves 1,341 ready to play. You can move backward or forward without awarding floor rewards. Browsing the tower and choosing a cabin only loads the board. [Orbital battle-result coverage](official-save-experiment.md#orbital-stage-closing-and-victory-progress-without-rewards)

### Colosseum

Open **Game modes → Colosseum** to fight a practice opponent built from your own account. Set your attacking team in Guardian Tales. Practice grants no trophies or rewards.

#### Build a rival

1. Under **Load a preset or saved defense**, start with **My defense**, an in-game attack preset or **Empty team**. Saving a practice defense leaves the source team intact.
2. Select a portrait to change the hero. The list shows 6★ heroes first. Filter by element or search by name or ID. The editor picks the first available compatible exclusive weapon, prioritizing rarity and then level. Loading a saved team keeps its equipment.
3. Select a gear slot to change it. Each owned copy can appear once per team, even when equipped elsewhere. Filter cards by bonus and relics by family. PvP damage relics appear first. Within a family, higher PvP bonuses take priority.
4. Drag a **Defense team** row or focus its portrait and press **Alt + Up/Down**. The first hero leads. The crown swaps a hero with the leader. Each hero keeps their gear and board cell.
5. On **Rival positions**, drag a defender or select two cells to move or swap. The front is on the left, matching the red side of **Position Settings** in-game.
6. Name the team and choose **Save defense**. Assign it under **Practice opponents**, then press **Refresh** in Colosseum. An empty slot repeats the first available assigned rival. The portraits and miniature formation under each selector preview the opponent. Gold marks the leader.

**Max accessories** starts enabled for new teams. **Max weapons & shields** is optional. Saving raises supported levels, limit breaks and existing option values on the rival copies only. Rarity and engravings stay unchanged. Rivals use your heroes, collection and Mastery. Save again to recalculate after upgrading equipment.

#### Compare two defenses

Load a saved defense, change the name and adjust the formation or gear. Choose **Save as new** to keep both versions. **Save changes** updates the selected defense instead. Assign the original to slot 1 and the variation to slot 2, then press **Refresh** in-game. Keep the same attack team to compare the two setups.

**Use my defense** clears the assignments and keeps the saved teams. Press **Refresh** again to return to the usual opponents. If a team becomes unavailable after removing a hero or item, repair it and save again. The backend skips unavailable teams.

Host checks covered three distinct opponents. A player confirmed that the web formation matched the opponent grid in-game. Individual stat bonuses and combat outcomes have not all been verified.

### Tetis

Select one of three chapters to edit its highest cleared floor. Seasons 2 and 3 also support Guardian Tactic Level and XP, the specialty skill tree, Guardian spells and seasonal artifacts. The equipped spell and artifacts carry over when playing an archived chapter. Finish any active battle, save the changes and reopen the Tetis lobby. [Chapter limits, training and loadouts](tetis.md#editing-a-test-save)

## Services and artwork

**Services** controls the game backend, content CDN and inventory server individually. After updating the project, restart the inventory server and reload the dashboard. When upgrading from an older version with no service registration, relaunch each service once in its usual terminal.

**Services** shows the expiry dates of the backend’s server certificate and its signing certificate authority (CA) in local time. At startup, the backend renews an expired server certificate or one with less than 48 hours remaining, provided the CA permits it.

- **Windows and macOS launchers.** Start a new launcher session to replace an expired root or one with less than 48 hours left. If recovery is pending, use **Restore MuMu** first. You can leave the launcher closed between sessions.
- **Standalone backend and bridge.** Follow [Replace an expiring or expired CA](mumu-client.md#replace-an-expiring-or-expired-ca) and restart the bridge so Android uses the new CA.

The panel uses sprites, UI atlases and scenery from your imported game resources. The standalone command installs missing readers with its own Python interpreter. If installation fails, it opens with placeholders and retries on the next launch. To install them explicitly, use the checkout’s virtual environment.

```powershell
.\.venv\Scripts\python.exe -m pip install ".[panel-art]"
```

English equipment names come from the catalog’s English name table. For an older pack, place the matching decoded `cache/strings-bin-enUS` export at `local/client-data/reference/strings-bin-enUS`, then restart the panel. A custom header icon belongs at `local/panel-art/brand.png` or in the artwork directory passed with `--art-dir`.

Browsers reuse artwork for 15 minutes. Rendered sprites and scenes are also cached on disk under the user’s `guardian-tales-local/panel-art` cache and rebuilt when their source bundles change. When saving a render, the panel checks that cache subdirectory at most once per day per process. It removes generated entries unused for 30 days and abandoned render temporary files older than one day. The dashboard fetches account and editor state fresh. In the Android Book of Contents, the CDN also uses local artwork for Recommended cards when available. [Resource pack contents](offline-content.md#what-this-release-preserves)
