# Acorn care bot

This bot sends shared feeding and cleaning checklists to one Telegram topic.
It stores each task and caregiver confirmation in one persistent record.
It runs without ZeroClaw, an AI model, or third-party Python packages.
The application requires Python 3.12 or later and Linux file locks.
The cat's name is `Acorn` in the configuration and messages.
The source repository is [LionZXYOrg/acorn-care-bot](https://github.com/LionZXYOrg/acorn-care-bot).

The example plan uses `07:00`, `14:00`, and `19:00` in `Europe/London`.
The legacy example washes bowls and wipes the feeding area once daily at breakfast.
Litter cleaning runs at breakfast and dinner. The legacy example replaces water only at breakfast.
The active home plan keeps bowl washing and water replacement at breakfast only.
Dinner keeps litter cleaning. Explicit cleaning transfers remain separate from this routine.
Lunch has no routine cleaning.

Quiet hours run from `23:00` to `07:00`, including seasonal clock changes.
Wet and dry food portions use their exact stored weights in grams.
Checklists, reminders, buttons, and transfer confirmations use the same unit.
Old fraction-based text buttons still confirm only their original saved tasks.
This display format does not change portions, stage dates, or the feeding schedule.
The example preserves the owners' original gram amounts and stage dates.
It is not a veterinary prescription or a permanent allowance for a growing kitten.

## Shared care records

Each button identifies a saved task, not the words on the button.
The date and time stay in the message, not in the button label.
The bot accepts only configured numeric caregiver IDs in the configured chat and topic.
It rejects future tasks and buttons from another bot or an unregistered message.
It saves a confirmation before it answers the button press.
A second press does not issue another portion or replace the first caregiver.
Messages show the caregiver's `@username`, or their Telegram name when no username exists.
Numeric IDs remain the internal identity and never grant access through a display name.
The bot refreshes names from accepted interactions and attempts a Telegram member lookup at startup.
Existing confirmations keep their original author IDs, times, and portions.
If no name is available, messages show `участник` instead of the numeric ID.

Reminders include only tasks that remain open.
An old feeding becomes a confirmation question when the next meal arrives.
The bot does not ask caregivers to issue an old portion again or add it to a later portion.
A health hold stops stage changes but keeps care reminders active.
Unknown delivery outcomes require review instead of an automatic resend.
A definite Telegram rate-limit response can retry after its delay.

## Move a task to the next care time

Each task row has its completion button on the left and `К следующему уходу` on the right.
The right button means “move to the next care time.”
Adding or displaying these buttons does not change tasks, portions, or the recurring schedule.
The separate test button does not move or complete care tasks.

When you press `К следующему уходу`, the bot marks that source task as skipped now.
It cancels that task's repeats and snooze.
The source message shows the skip, caregiver, and next care time.
This action does not mark the task as completed.

The destination is the next scheduled care time after the press, not after the source task's original time.
The bot uses confirmed schedule changes and the active diet stage, including a health hold.
It stores a pending transfer in `carryovers`, a separate queue of one-time reminders.
It does not create a future checklist when you press the button.
The checklist still gets its normal first announcement when that care time arrives.

At the destination, the bot merges reminders of the same kind into one task.
It keeps source task identifiers in `carried_from` and records each move in the audit history.
A cleaning task can become a one-time lunch task, even when lunch has no routine cleaning.
The recurring cleaning schedule stays unchanged.

### Food safety

Food transfers use the saved `food_transfer_policy` setting.
The default, `planned_only`, keeps the next portion unchanged and does not add missed food.
If that food is absent from the next slot, the default policy does not create a food task.

With the owners' confirmation, set `food_transfer_policy` to `add_full` in the care configuration.
This policy adds the entire transferred amount to the next care task of the same food type, including the next day.
If that slot has no planned portion, the bot creates a one-time task containing only the carried food.
The recurring portion plan does not change.
This setting records an owner instruction. It is not a veterinary recommendation.

The target stores `planned_grams`, `carried_grams`, and the combined `grams` amount.
Its checklist shows the total and the amount included from transfers.
The queue stores the exact source amounts in `food_grams`.
The target stores each applied source amount in `carried_portions`, so repeated application cannot add it twice.
A chained move carries the source's entire combined amount once, not its ancestors again.
The button response states the carried amount and destination time.

Old transfers without recorded food amounts keep their original reminder-only meaning.
Changing the policy does not reinterpret old skips or old transfer records.
An unconfirmed task does not transfer food automatically.
A plain skip does not transfer food.
Cleaning transfers do not change food amounts.

Only the configured numeric caregivers can use these buttons in the configured chat and topic.
Future tasks and forged message bindings cannot change care records.
A second press cannot move a closed source again or replace its caregiver record.
If the destination task is already closed, the bot rejects the move and leaves the source unchanged.

The queue uses the destination's date and time as its identifier.
If an operator changes that time after a transfer, the operator must review the pending queue before migration or deployment.
This version does not automatically move queued transfers to a replacement schedule time.
The standalone bot does not offer schedule-change commands.

## Configuration

Copy `config.example.json` to a protected location outside the checkout.
Set its caregiver mentions and make sure that its portions match the approved plan.
The application loads that file before it creates care state.
If a state file exists, the bot preserves its care plan except for the startup switches described below.
A different timezone requires an explicit migration.

The example sets the optional boolean `bowls_morning_only` to `true`.
A schedule snapshot is a saved copy of meal slots.
When this flag is `true`, startup removes routine nonbreakfast bowls from saved and pending plans, plus today's and future schedule snapshots.
Earlier schedule snapshots stay unchanged. The change does not alter meal times, portions, stage dates, quiet hours, holds, pauses, confirmations, or transfers.
It does not create or replay a breakfast checklist or create a future feeding.

Existing open routine nonbreakfast bowls tasks for today or later become `skipped`, not completed.
The record keeps the reason `bowls_morning_only` and an audit entry, a saved record of the change.
Their repeats and snoozes stop. Completed tasks, skipped tasks, and earlier tasks stay unchanged.
One-time cleaning transfers still run, including tasks with `carried_from` and queued transfers to existing tasks.

Restarts do not repeat the change or its audit entry when the saved plan and tasks need no changes.
Removing the flag or setting it to `false` does not restore the previous cleaning frequency.

To keep scheduled checklists without automatic repeats, set `automatic_repeats` to `false` in the care configuration.
The default is `true`.
The bot applies an explicitly configured value at each startup, including when a state file already exists.
This reload changes only the repeat setting, not the saved portions, meal times, confirmations, holds, or transfers.
Open tasks stay open and their buttons still work.
An explicit snooze still sends one reminder at the requested time.
It does not restart automatic repeats.
Queued automatic repeat messages are suppressed before delivery.

To omit previous-feeding reminders, set `previous_feeding_reminders` to `false` in the care configuration.
The default is `true`. The bot applies explicit values at startup, after it loads the nutrition plan.
From the next meal onward, automatic messages omit old food tasks, their buttons, and previous-feeding warnings.
This also suppresses an old food task's snooze after the next meal starts.
Current food, cleaning, and treatment reminders stay unchanged.
Saved task status, food amounts, and explicit transfers stay unchanged.
Owners can still inspect and confirm historical tasks.

To stop separate advance nutrition notices, set the boolean `nutrition_advance_notices` to `false` in the care configuration.
The default is `true`. Startup applies an explicit value to saved state, after it loads the nutrition plan.
The bot also filters notices that it prepared before the change but did not send.
Meal checklists, morning portion-change notices, treatments, confirmations, transfers, and health holds stay unchanged.
Both home profiles set this flag to `false`, so no separate 19:30 nutrition notice runs.
The legacy example has no advance nutrition notices and leaves the flag unset.

### Scheduled treatments

The optional `treatments` list adds owner-approved treatment reminders to care checklists.
Each definition includes an identifier, start date, interval in calendar months, meal slot, text, and approval record.
The bot records the owners' instructions. It does not prescribe medication or calculate a dose.

The home configuration includes the veterinary schedule confirmed by `palmette` in message `telegram_-1004424243504_655`.
The first reminder is November 10, 2026, at lunch, as requested in message `telegram_-1004424243504_656`.
The optional `first_slot` changes only the start date's meal. Later reminders stay at breakfast.
The interval is three calendar months, not 90 days.
The next dates are February 10, May 10, August 10, and November 10, 2027.
The checklist text is `💊 Credelio Chew 48 mg, 1 tablet, после еды`.
This owner-confirmed schedule is not general treatment advice for other cats.

Treatment rows appear under `💊 Обработка` after feeding and before cleaning.
Each row has completion and next-care transfer buttons.
A transfer moves one saved treatment occurrence. It never adds tablets or changes food portions.
Repeated presses cannot create another dose or overwrite a completed treatment.
Postponement does not shift the original quarterly dates.

Startup applies explicit treatment configuration without resetting existing care state.
If the scheduled checklist was already announced, the existing worker sends a treatment-only addition with buttons.
It does not repeat breakfast, reopen closed tasks, or create another scheduler.
Restarts preserve treatment confirmations, transfers, and delivery records.
The bot does not collect missed treatment dates into a combined dose.
Unresolved earlier treatment requires clarification before another dose reminder.

### Approved December food transition

`nutrition-plan-2026-12-r2.json` contains plan `nutrition-2026-12-06-r2`, effective December 6, 2026.
The original December plan remains unchanged for audit.
Message `telegram_-1004424243504_793` moves the December 7 stage and all later stages one day earlier.
Both home deployment profiles install this plan. The suspended suite remains inactive.
The old immutable November plan stays in the repository for audit and migration tests.

`palmette` reported veterinary approval of approximately 234 kcal/day and the transition in message `telegram_-1004424243504_784`.
Message `telegram_-1004424243504_786` confirms no further food after the reported intake and stops storage reminders.
The bot records these approvals. It does not independently calculate or verify the calories.

The earlier December 6 dinner-only remainder is superseded, not added to the new portions.
The December 6 lunch is 30 g Мусс, 13 g Jelly, and 8 g Гастро сухой.
The December 6 dinner is 30 g Мусс, 12 g Jelly, and 9 g Гастро сухой.
Saved breakfast tasks and earlier intake records stay unchanged.
Do not backfill an earlier meal.
The bot records the already eaten 41 g mousse, 16 g Jelly, and 13 g GI dry separately.
It does not reissue those amounts or mark any saved task completed from that report.
Existing explicit transfers remain saved and can add previously approved one-time tasks or food.

Meals still run at 07:00, 14:00, and 19:00 in `Europe/London`.
The plan file contains every exact meal portion and stage end date.
The transition ends December 18. The final daily portions are 85 g Jelly and 38 g Kitten Dry.
The product labels are `Мусс`, `Jelly`, `Гастро сухой`, and `Kitten Dry`.
Treatment instructions, caregiver mentions, cleaning routines, and buttons stay unchanged.

When `nutrition_advance_notices` is `true`, stage notices run once at 19:30 on the day before each change.
The first shifted advance notice falls before approval and is not sent late.
The remaining notice dates are December 6, 7, 8, 10, 12, 15, and 17.
They mention both caregivers and show only tomorrow's breakfast products and grams.
The first-morning banner also shows only that meal, not daily totals or later meals.
Automatic repeats and previous-feeding warnings remain disabled.
There are no can-storage reminders. The plan retains the requirement not to issue expired open-can food.
The package storage limit remains unknown. A later serving needs a safe source within that limit.

The plan sets `food_transfer_policy` to `planned_only` during installation, including on an existing state file.
Future food moves do not add uneaten grams to another meal.
Existing recorded transfers keep their original amounts and product identities. Cleaning transfers still work.
A product mismatch keeps the queued transfer for review instead of discarding it.
Startup preserves saved task snapshots, confirmations, health holds, pauses, and delivery records.
If a health hold exists, the held portions remain active until the owners approve resumption.
Before deployment, review live holds, queued transfers, and any already saved December 6 checklist.
A saved checklist is not regenerated or sent again to apply new portions.
Use the existing worker for the dinner push. Do not create a second scheduler or receiver.

The optional `notice_scope: breakfast` sets breakfast-only advance notices.
The optional `food_display: labels` saves short product labels in new task snapshots.
These fields do not change historical product snapshots or old immutable plan files.
The plan's `reported_eaten` entries populate separate intake records once during installation.
Storage safety metadata does not start a reminder or authorize expired food.

### Historical November food transition

The December plan replaces this plan from December 6 onward. The file below remains unchanged.

`nutrition-plan-2026-11.json` contains the revised plan approved on November 9, 2026, in message `telegram_-1004424243504_634`.
The latest approval replaces all earlier November portions and uses Kitten in Jelly, not the earlier wet product.
The first stage starts on November 10 and runs through November 29.
The transition runs from November 30 through December 12.
The final daily ration contains 170 g of Royal Canin Kitten Wet Food in Jelly and 42 g of Royal Canin Kitten Dry Food.
December 5 has 41 g of GI mousse at breakfast, with none at lunch or dinner.
The bot keeps this exception exactly as approved.
Nine notices run at 22:00 Europe/London on the day before each stage.
The first notice is due November 9. A rollout after that date cannot deliver it on time.
The file records exact portions for each meal, not a calculated allowance.
The 195 g can and 85 g pouch are package weights, not meal portions.

To enable this plan, place the complete file contents under `nutrition_plan` in the mounted care configuration.
Startup installs future stages before their start date, so the first advance notice can run.
Earlier stage dates and portions stay unchanged.
Startup applies each approved plan identity once and records its source message and content digest.
It preserves saved task snapshots, confirmations, queued transfers, meal times, reminder pauses, and health holds.
The optional `care_slots` field updates only current and future cleaning schedules.
Earlier schedule records and existing cleaning tasks keep their original meanings.
Each new cleaning task saves its action text, so evening water checks do not become morning water replacements.
A held stage keeps its earlier portions until the owners approve resumption.
The change increments the configuration revision so an earlier proposal cannot replace the new plan.
Reusing an applied identity with different contents stops startup instead of silently replacing approved portions.

Food tasks distinguish `wet`, `wet_new`, `dry`, and `dry_new`.
The first pair contains the old and new wet products. The second pair contains the old and new dry products.
Messages start with caregiver mentions, then the meal title, such as `🐾 Экорн · Завтрак`, and `📅 23 ноября · 07:00`.
The `🍽️ Кормление` section shows only the current meal, with exact grams and product names.
For example: `☐ 11 г Gastrointestinal Kitten — старый влажный.`
Morning care groups litter, bowls, and water under `🧹 Утренний уход`.
The latest plan adds evening litter, used bowls, and a drinking-water check under `🧹 Вечерний уход`.
Lunch includes care only after an explicit transfer.
Buttons distinguish old and new products. Legacy configurations keep their earlier presentation.
A transfer adds food only to the same product, even after a stage change or midnight.
An old-product transfer cannot add Loaf to Jelly. A queued product mismatch stays saved for review.
Products with zero planned grams produce no task unless an explicit transfer adds that product.
Existing task snapshots keep their original text and portions.

At 22:00 in `Europe/London`, the existing reminder worker announces the following day's stage and its daily portions.
The notice runs once on each of November 9, 29 and December 1, 3, 4, 5, 7, 9, 11.
It runs even when automatic task repeats are off.
A health hold suppresses transition notices but keeps scheduled care active.
Advance notices use `😱 Экорн · Завтра меняем порции!`, the new daily totals, and `🐾 С завтрашнего завтрака кормим по новым граммовкам!`
Only the first breakfast of a new stage includes `🔄 Сегодня новые порции!`.
Updated or refreshed checklists omit this line. Transition meals show their stage number.
After December 9, food rows use the full names of the regular products.
Routine checklists never list all three meals or daily totals.
This plan replaces the earlier provisional dry-only stage and its 78 g notice.

Do not restore an older image after this migration without reviewing the saved product-specific tasks and approved plan.
Older images do not support the new food types.
The original example remains available for legacy installations and tests.

Set the following environment variables before startup:

| Variable | Value |
| --- | --- |
| `TELEGRAM_BOT_TOKEN_FILE` | Protected file that contains the new bot token. |
| `TELEGRAM_BOT_TOKEN` | Alternative token input when no token file is configured. |
| `TELEGRAM_CHAT_ID` | Numeric Telegram chat ID. |
| `TELEGRAM_TOPIC_ID` | Numeric topic ID in that chat. |
| `TELEGRAM_ALLOWED_USER_IDS` | Comma-separated numeric caregiver IDs. Usernames do not grant access. |
| `ACORN_CONFIG_PATH` | Protected care JSON file. The default is `config.example.json`. |
| `ACORN_STATE_PATH` | Persistent record. The default is `/data/state.json`. |
| `ACORN_FRESH_START` | Set to `1` to start a new state file at the next planned meal. The default is disabled. |
| `ACORN_HTTP_HOST` | Health server address. The default is `0.0.0.0`. |
| `ACORN_HTTP_PORT` | Health server port. The default is `8080`. |

A configured token file takes precedence over the token environment variable.
If the file is missing, the bot refuses startup instead of using another token.
Keep the bot token and care records out of Git.
You can version nonsecret chat, caregiver, and diet configuration separately from the bot token.
Restrict access to configuration that contains private identifiers.
Keep configuration and state mounts readable only by the service account.
The container uses user and group `10001`.

## Start the service

Use a new bot token. Do not reuse the assistant token.
Give the new bot access to the target group and topic.
Configure its numeric caregiver IDs before startup.
The service refuses an existing webhook instead of deleting it.
A competing Telegram poller stops this service.

After setting the environment variables and mounting persistent storage, run:

```bash
python3 service.py
```

The service starts one Telegram polling loop and one reminder worker.
A process lock rejects a second writer to the same state file.
The bot persists the Telegram update offset with each processed change.
`/livez` reports process health. `/readyz` requires a recent poll and a recent reminder check.
The endpoints return no task, identity, configuration, or secret details.
Do not expose them through a public route.

## Caregiver commands

Use inline buttons for ordinary confirmations.
For an open-task summary, send `/status` in the configured topic.
For one exact task, use these commands:

```text
/done 2026-10-20_07:00_wet
/skip 2026-10-20_07:00_bowls
/snooze 2026-10-20_07:00_water 30
/eaten 2026-12-06_19:00_wet 12.5
/health_hold Appetite or stool problem. Stage changes need review.
```

A task identifier contains its date, meal time, and type.
Food types are `wet`, `wet_new`, `dry`, and `dry_new`.
Cleaning types are `litter`, `bowls`, and `water`.
Snoozes accept `30` or `60` minutes.
The bot does not treat an ambiguous “done” as completion of every task.
It accepts old text-button labels only when they match one stored task exactly.
Completion buttons and `/done` record that somebody issued the portion. They do not record eaten amounts.
Use `/eaten TASK_ID GRAMS` to report actual intake for one saved food task.
The amount is the total eaten for that task, not an extra amount to add to the previous report.
A later report corrects that task's intake. Earlier reports remain in `eaten_reports` for audit.
The December 6 imported daily report has no task identifier and is not another scheduled portion.
The command accepts zero and decimal grams. It rejects future tasks, cleaning tasks, and invalid numbers.
It does not complete, skip, transfer, or change any portion. It does not infer intake from buttons.
A health hold requires veterinary advice before the owners resume the transition plan.
This version does not infer care reports from free text or offer a command to change the diet.

## Start without old care records

If the owner approves a start without old records, use a new, empty state volume.
Set `ACORN_FRESH_START=1` before the first startup.
Do not mount or copy the old care record.
Do not run the old and new reminder services together. Duplicate reminders can cause a repeated food portion.
This alternative does not require an import.

The bot saves a cutoff time when it first links the new file to its bot, chat, and topic.
It creates no checklists with planned times at or before that cutoff.
The first checklist appears at the next planned meal.
It does not import old confirmations or queued transfers, or mark earlier tasks as completed or skipped.
The diet start date, stage dates, portions, and future meal times stay unchanged.

The cutoff survives restarts, even when you remove the flag.
After downtime, the bot still catches up meals after the original cutoff.
The flag does not reset an existing volume or add a cutoff to an existing standalone state file.
It preserves existing tasks, confirmations, and queued transfers.
An existing care-only state file still requires the explicit import below.
Without the flag, a new state file catches up meals from the configured diet start date.

## Import an existing care record

Use this alternative to preserve existing confirmations, queued transfers, and care history.
Do not start old and new reminder services together. Duplicate reminders can cause a repeated food portion.
The existing service remains responsible for reminders until an explicit cutover.
An existing care-only state file cannot become live state through an implicit startup.
The import is an offline step that requires a separate output file.

1. Stop the old care scheduler before exporting its record.
2. Stop any other process that can update that record during the cutover.
3. Copy the record to a protected location outside all Git checkouts.
4. Make sure that the configuration uses the source record's timezone.
5. Run the import with the numeric ID of the operator:

   ```bash
   python3 migrate.py \
     --source /protected/old-state.json \
     --output /protected/imported-state.json \
     --operator-id NUMERIC_OPERATOR_ID \
     --confirm-old-scheduler-stopped
   ```

6. Review the imported task states, pending schedule changes, health hold, and caregiver provenance.
7. Mount the imported file at `ACORN_STATE_PATH` with owner `10001:10001`.
8. Start the new service and make sure that `/readyz` succeeds.
9. Test one confirmation with the new bot before ending the cutover.

The import preserves care configuration, history, task states, and caregiver audit records.
It also preserves queued transfers, source skips, and destination links. A record without a transfer queue needs no care-schema conversion.
It discards transport state, pending sends, old inline panels, and old bot message bindings.
It does not send a Telegram message or overwrite an existing output file.
Keep the original backup until the new service passes the cutover test.
If the new service is not ready, keep it stopped before resuming the old service.

## Tests and image publication

Run the offline tests from this directory:

```bash
python3 -m pip install PyYAML==6.0.3
# Install Helm 3.19.5 before chart tests.
python3 -m unittest discover -s tests -v
```

The tests use generated records, fake Telegram requests, and local health servers.
They cover shared confirmations, stale and future buttons, quiet hours, stage notices, health holds, migration, and uncertain sends.
Transfer tests cover food safety, queue persistence, merged sources, schedule boundaries, button layouts, and saving records before button responses.
Fresh-start tests cover cutoff boundaries, clock changes, restart catch-up, and protection of existing records.
The tests also reject retired names in tracked files and require `Acorn` in the example configuration and messages.
No test needs a real bot token, Telegram history, or private runtime state.

GitHub Actions runs the tests on Python 3.12 and 3.13.
It also renders, validates, and packages the Helm chart.
Greenwich code and its offline regression tests live in this repository, not in infra.
On `main`, it publishes `linux/amd64` and `linux/arm64` images to GitHub Container Registry (GHCR).
The image name is `ghcr.io/lionzxyorg/acorn-care-bot`.
Each image has a `sha-COMMIT` tag and a moving `main` tag.
Deployment manifests must use the tested commit tag or image digest, not the moving tag.
The public package needs no registry credential.
The workflow uses its short-lived `GITHUB_TOKEN` to publish images.
A local container build needs Docker:

```bash
docker build --tag acorn-care-bot:local .
```

The [infra repository](https://github.com/LionZXYOrg/infra) contains the Flux deployment.
The existing Acorn Deployment remains live until a coordinated cutover to the shared suite.
The shared suite stays suspended with zero replicas during preparation.
It reuses the existing Acorn token and saved care record without a fresh start.


## Shared Telegram gateway

The same image also runs `gateway.py`, a shared Telegram connection for isolated worker containers.
Only the gateway receives the real bot token. Workers use `TELEGRAM_GATEWAY_SOCKET` instead.
If that variable is present, Acorn never falls back to a token or a direct Telegram request.
Standalone Acorn operation remains available when the variable is absent.

Each worker has a private Unix socket and a distinct Linux user ID.
The gateway checks the caller's kernel identity before accepting a request.
Its registry assigns methods and one chat/topic destination to each worker.
Only the gateway polls Telegram. It saves update queues and its offset in SQLite before acknowledging upstream updates.
Workers retain their existing saved offsets and acknowledge their own queues only after saving application changes.
A queue limit stops polling rather than dropping addressed updates.

The gateway records confirmed outgoing message IDs with their owner.
A worker cannot edit, pin, unpin, or delete another worker's message.
Callback answers require a callback that the gateway routed to that worker.
No worker can change webhooks, global commands, topics, or all pins.
Each module has a separate upstream request slot and a limit of 60 requests per minute.
Each module can retain at most 100,000 owned message receipts before an operator must review its storage.
Transport errors retain their uncertain-delivery flag, and the gateway never retries a send.

For the first migration, `gateway_seed.py` copies only saved Acorn message receipts and its offset.
It reads care state without modifying it and refuses an active old-service lease.
The gateway binds this snapshot to the same bot, chat, and topic.
Later restarts use the gateway database and do not accept new worker-authored ownership imports.
Care state, health holds, portion history, and pending transfers remain on Acorn's existing volume.

The [Helm chart](charts/telegram-bot-suite) defines the container and volume boundaries.
The [operating procedure](docs/shared-suite.md) covers preparation, cutover, rollback, and bin-state migration.
The [home deployment procedure](docs/home-deployment.md) covers the bot-owned manifests and public deployment profile.
The infrastructure repository selects the tested source commit and matching image digest.
The preparation keeps the new suite suspended with zero replicas until a coordinated cutover.
Containers share the pod network and host kernel. They are not separate virtual machines.
The gateway and node administrator remain trusted because the gateway can use the shared token.
A module addition needs a unique registry route, Unix user, socket volume, configuration, and its own state volume.

### Pause and drain before rollback

The gateway uses a private pause file, `/gateway/private/pause-polling` in the deployed suite.
Only an operator in the gateway container can create this file.
A pause stops new upstream polls but keeps worker sockets and existing update queues available.
The `/drainz` endpoint returns HTTP 200 only after polling stops and every worker acknowledges its saved queue.
Do not stop workers before this queue drains. Telegram can already consider those updates acknowledged.
If a worker cannot drain, keep both receivers stopped and recover the saved queue offline.

After draining, stop the shared suite before restoring a standalone receiver.
Preserve the gateway database, ownership receipts, and original polling offset.
Before returning to the suite, reconcile any updates processed by the standalone receiver during rollback.
Do not assume that removing the pause file makes an old gateway database current.
