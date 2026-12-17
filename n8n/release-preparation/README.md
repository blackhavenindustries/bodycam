# Standalone publishing automation

This pipeline takes completed media and explicit publishing metadata as inputs. It runs independently of production and rendering. Neither n8n workflow has a generation trigger. The optional six-hour monitor only reads Rumble. Keep media, case folders, approvals, receipts and credentials outside version control.

## Independent Windows setup

Run from the checkout root with Python 3.12 or newer, Git, Podman and ffprobe. Use a dedicated publishing environment. Adjust the absolute Windows paths in the example and the native workflow for your installation. The Podman runner rewrites workflow commands for its isolated container.

    py -3.12 -m venv tools/uploader-venv
    & tools/uploader-venv/Scripts/python.exe -m pip install -r n8n/release-preparation/requirements.txt
    git clone https://github.com/djkenada/Rumble-Upload.git tools/Rumble-Upload
    git -C tools/Rumble-Upload checkout --detach 5407e8e407a9475f65d4de391e29b4e973e86727
    & tools/uploader-venv/Scripts/python.exe -m unittest discover -s n8n/release-preparation

The account checks are specific to Donut Dispatch. Browser operations require the authorized Blackhaven Chrome profile. The Rumble batch expects exactly one approved MP4 in Long-form and a lead entry formatted as `1. lead.jpg — Title` in upload-pack/upload-copy.md. Place the referenced cover and description.txt beside that file. Supply a separate approved long-form list in a private `upload-pack/rumble-hashtags.json` file even when the description already contains hashtags. For example, use `{"hashtags":["#PoliceBodycam"]}`. Use that file with `{"hashtags":[],"hashtag_exception":"Approved reason"}` for intentionally hashtag-free copy. Shorts use their manifest rows. Both the standalone batch and queue adapter add missing approved hashtags to the visible description and validate the result before creating the queue.

## YouTube batch workflow

Use the existing case configuration from the project root. This prepares the full episode and Shorts together in a network-isolated n8n container, then rehearses the Google SDK locally. It never calls the live submission method.

    & tools/uploader-venv/Scripts/python.exe n8n/release-preparation/run-podman.py "deliverables/example-case/youtube-release.json" --check-adapters --rehearse-youtube

Add --verify-youtube for the optional authenticated Windows readback while every release is still scheduled. This requires existing video and playlist IDs and the encrypted Donut Dispatch credential. It checks ownership, processing, file name and byte count, visibility, publish time, category, language, audience, titles, descriptions, unordered tags, caption availability, thumbnail similarity and playlist order. It does not edit or reschedule anything. A mismatch or unavailable check fails the audit. The scheduled-batch verifier is for use before the first release. It will reject elapsed timestamps. For an initial exact English cue and timestamp check, run the following command once. Caption downloads consume substantial API quota. Do not poll this mode. If YouTube reports quotaExceeded, wait for the daily reset before repeating a live check.

    & tools/uploader-venv/Scripts/python.exe n8n/release-preparation/youtube_verify.py "deliverables/example-case/youtube-manifest.json" --deep-captions

 Thumbnail matching uses the largest available image and compares its center crop to the approved file. It is a visual approximation. Local SHA-256 values identify changes on disk. YouTube does not return source-file hashes.

For another case, copy the configuration into its own case directory. Replace all asset paths, titles, copy, hashtags, tags, audience choices, release times and output path. Clear previous IDs and hashes for new content. Use explicit offsets for each release. Review Chicago and UTC times in youtube_workflow.jobs_in_playlist_order. The planner rejects elapsed schedules and duplicate files, IDs or out-of-order Shorts. Use the supplied English, News & Politics and general-audience settings only where appropriate. No upload, publication, comment or recurring process starts from these commands.

Keep existing Studio IDs and source hashes when reconciling. If a browser upload times out, inspect Studio and the channel inventory before retrying. Record each existing video ID in youtube_video_id, set youtube_playlist.id, and rerun verification. Existing IDs block insertion. A separate insertion guard searches the channel uploads for title or filename/size matches even if the local ledger is empty. Unindexed drafts may still require manual reconciliation.

The playlist order is numbered Shorts followed by the full episode. Missing items are reported, never automatically removed or reordered. The end screen, related links, thumbnail experiments and pinning remain Studio tasks. Verify phone and Advanced Features eligibility. Keep the full video private until scheduled release. Only after it is public, check each Short for an existing correct Related video before linking it. A first comment and pinned copy are distinct. Only the pinned copy is rehearsed for Shorts.

# Local release preparation

This manual n8n workflow checks five local release packages and writes a manifest. It does not upload, schedule or publish. Complete privacy, rights and editorial reviews before release.

1. Copy `config.example.json` to `config.json` in this folder. Fill the `defaults.long` and `defaults.short` video, cover, title and description with absolute paths visible to n8n and the intended copy. Each destination can override any default by adding the same key under `destinations.youtube_full`, `youtube_shorts`, `instagram_reels`, `tiktok`, or `facebook_reels`. Set `hashtags` to the approved list of visible `#Hashtag` tokens and include each exactly once in the final description or caption. Optional fields include `comment`, `youtube_tags` (an array of backend tags), and `cover_frame` (a reference or seconds). A comment generates a manual posting and pinning task. The cover path points to an existing image; the workflow does not extract a frame.
2. Set `schedules.long` for YouTube full and `schedules.short` for the four short destinations. Use future ISO 8601 timestamps with seconds and an explicit offset, e.g. `2027-01-05T12:30:00-06:00` or `2027-01-05T18:30:00Z`. Set offsets appropriate to the date, including daylight saving time.
3. Optional per-destination `max_video_bytes` and `max_duration_seconds` restrict the checks further. Baselines used here are YouTube 256 billion bytes and 12 hours for full videos; YouTube Shorts 256 billion bytes and 180 seconds; Instagram Reels 1 billion bytes. These are conservative local checks and are not guarantees of current platform eligibility or account-specific limits. TikTok and Facebook have no built-in limits; set your own as needed. `ffprobe` points to the local copy and may be changed.
4. Build the local image once from the project root (requires a running Podman Desktop machine and Windows Podman CLI):

   ```powershell
   podman build -t localhost/bodycam-release-n8n:2.50.8 D:\work\Bodycam\n8n\release-preparation
   ```

   Building may access the network to obtain the base image and packages. The batch itself runs with networking disabled. The image must be built before running a batch.
5. Run from Windows PowerShell, providing the absolute Windows path of the configuration:

   ```powershell
   & 'D:\work\Bodycam\tools\uploader-venv\Scripts\python.exe' 'D:\work\Bodycam\n8n\release-preparation\run-podman.py' 'D:\work\Bodycam\n8n\release-preparation\config.json'
   ```

   The runner uses Windows Podman by default. Use `--distribution NAME` to use rootless Podman in a WSL distribution instead, or `--image IMAGE` to choose a different local image. Build the image in the selected Podman connection. The runner starts a disposable n8n container, imports a fresh workflow, and executes it. It mounts referenced existing media read-only, uses a temporary writable staging directory and disables container networking. It restores Windows asset paths in the final manifest and removes temporary state. No n8n server or persistent credentials are needed. It exits nonzero if the container or workflow fails. The supplied configuration and output location remain Windows paths; `ffprobe` in the configuration is overridden by the container's local `ffprobe`.
6. Open the manifest and inspect each destination's `issues`; one bad package does not prevent the other packages being recorded. Invalid configuration or an unsafe output path fails the batch. Identical inputs do not rewrite the manifest. Changed inputs replace only an identifiable prior manifest atomically; choose a separate output path to preserve earlier results.

The original `workflow.json` also supports an existing local Windows n8n instance: import it, enable the Execute Command node if disabled, and adjust its command for your Python and config paths. The command runs with n8n's operating-system permissions; use a trusted local instance.

The checks include readable nonempty files, explicit future timestamps, actual video duration and dimensions, cover image stream and dimensions, and configured byte/duration limits. Landscape short-form videos are flagged. Checks do not establish codec compatibility, content suitability, account eligibility, or scheduling availability. The manifest contains paths and metadata rather than video files. Nothing is sent to a network service.

## Series configuration

Before any new scheduling submission, compare the complete intended description or caption with the approved visible hashtags for that destination. The planner blocks empty lists, missing or unapproved hashtags, and duplicates. For intentionally hashtag-free approved copy, set `"hashtags": []` and a nonempty `"hashtag_exception"` reason. Use the exact approved copy in the platform editor and inspect its visible field before submitting. Backend fields such as YouTube video tags and Rumble tags are independent checks. After saving, open the exact scheduled post, expand the live description or caption, and verify every hashtag and the schedule. Record discrepancies or unavailable evidence before calling the post verified. Reconcile its ID and slot before any retry.

As an alternative to `defaults` and `destinations`, set `series` to a name and `clips` to an array. Every clip has a unique positive integer `part`, absolute `video`, `cover` and `subtitle` paths, `title`, `description`, `hashtags` array, `comment`, `pinned_comment`, integer `cover_frame`, `cover_time` as `mm:ss.xx`, and a `schedules` object with explicit-offset timestamps for `youtube_shorts`, `tiktok`, `instagram_reels` and `rumble`. Each clip generates one manifest entry per destination. First and pinned comments remain separate manual tasks. Subtitle files are checked for existence and nonzero size; their contents and timing still require review.

## Optional read-only YouTube account check

On Windows, `youtube-readonly.py` can identify the signed-in channel using a Google OAuth **Desktop app** client JSON and the `youtube.readonly` scope. It uses the loopback redirect, PKCE and a random state. The Google client credentials and OAuth tokens are encrypted with Windows DPAPI under `%LOCALAPPDATA%\BodycamStudio\youtube-readonly`. The read-only credential only permits reads. The helper itself only calls `channels.list` with `mine=true`; it has no upload or publishing command.

```powershell
$py = 'D:\work\Bodycam\tools\uploader-venv\Scripts\python.exe'
$helper = 'D:\work\Bodycam\n8n\release-preparation\youtube-readonly.py'
& $py $helper self-test
& $py $helper authorize --client 'C:\path\to\desktop-client.json' --url-file "$env:LOCALAPPDATA\BodycamStudio-youtube-auth-url.txt"
```

Keep the process running, open the URL in the requested authenticated Chrome profile, and complete Google's consent screen. The URL file must not already exist; the helper removes it on completion or timeout. If the process is forcibly stopped, delete the URL file before retrying. A later `& $py $helper channels` reuses the encrypted credentials and refreshes the access token when necessary. The helper prints channel IDs and titles, never credentials or tokens. The original Desktop app JSON remains wherever it was supplied; secure or remove it separately when appropriate. To remove stored credentials, delete the `youtube-readonly` directory above.


For a separate upload-capable credential, first complete the read-only authorization above. Then run:

```powershell
& $py $helper authorize-upload --url-file "$env:LOCALAPPDATA\BodycamStudio-youtube-upload-auth-url.txt"
& $py $helper check-upload
```

The consent requests `youtube.readonly` and `youtube.upload`; the helper checks both granted scopes and compares the channel ID to the existing read-only credential before storing the upload credential in a separate DPAPI file. `check-upload` uses channel reads to confirm the two credentials still identify that same channel. Granting upload permission does not itself upload or schedule a video; this helper has no upload operation.

## TikTok and Rumble native scheduling handoff

Add `--native-handoff` to the Windows `run-podman.py` command to rebuild the local page after a series run. The runner stops the refresh if TikTok or Rumble entries have validation issues. Check the run result before using a previously generated page. The upload links open the native websites only when clicked, with no file or metadata attached.

To rebuild the page directly from an existing series manifest:

```powershell
& 'D:\work\Bodycam\tools\uploader-venv\Scripts\python.exe' 'D:\work\Bodycam\n8n\release-preparation\native-handoff.py' 'D:\work\Bodycam\deliverables\example-case\Shorts\release-manifest.json'
```

The page lists TikTok and Rumble entries in scheduled order, displays Chicago local time, marks elapsed slots, previews each video and links to its local video, cover and subtitle. Individual copy controls keep first and pinned comments distinct; manually check platform support and choose replacement times for past slots. The page sends no requests and performs no uploads or scheduling. `--output` selects another HTML path; keep local assets accessible from that location. Existing output is replaced only if it was generated by this tool.

## Optional native browser assist

`native-browser-assist.py` reads a single TikTok or Rumble manifest entry against an existing Chrome DevTools `--autoConnect` session. Verify Chrome Profile 1 yourself before using `--profile-verified`. The helper verifies the expected account on the live page and stops on mismatch or ambiguity. It does not attach files, operate the scheduler, submit, publish, or handle tokens. Open the native scheduler and choose the video yourself. All times still require manual review and scheduling.

```powershell
$py = 'D:\work\Bodycam\tools\uploader-venv\Scripts\python.exe'
$assist = 'D:\work\Bodycam\n8n\release-preparation\native-browser-assist.py'
$manifest = 'D:\work\Bodycam\deliverables\example-case\Shorts\release-manifest.json'
& $py $assist $manifest --platform rumble --part 1 --account DonutDispatch --profile-verified --page-id 17
```

Change the page ID to the target returned by `chrome-devtools list_pages --output-format=json`. For TikTok use `--platform tiktok --account donut_dispatch` and its page ID. If the TikTok profile link is not visible, `--open-profile-menu` explicitly opens the unique profile menu; rerun without the flag to check the account. `--open-page` explicitly opens the destination's native upload page. The default reads page state and reports the expected filename and manifest timestamp, account and selected-file match, available fields and any visible schedule; it never changes fields.

`--fill-metadata` is a separate explicit action. It fills only Rumble's visible unique title and description fields, and only when the exact expected account and selected filename are verified in the same page evaluation. It reads both fields back. TikTok metadata filling is disabled until safe live selectors are verified. If a site hides the filename or account, the helper stops and manual entry remains available. `--self-test` exercises offline fixture checks.

## GitHub uploader queues

Run from the Bodycam workspace on Windows with the local Podman image available.

```powershell
& tools/uploader-venv/Scripts/python.exe n8n/release-preparation/run-podman.py deliverables/example-case/Shorts/release-config.json --uploader-queues
```

The Windows stage uses tools/uploader-venv, TikTok-Uploader 1.2.0 (1cea92dd) and Rumble-Upload (5407e8e4). The two files in uploader-queues beside the manifest are offline inputs. The exporter checks both queues before creating the directory, reuses an identical result and declines to overwrite a changed queue. Keep earlier batches in separate folders.

* TikTok's tiktok-videos.json contains the local MP4, caption with hashtags, JPEG and host-local time. The Python client takes schedule as datetime.fromisoformat(item["schedule"]) on this same Windows time zone. The exporter verifies the conversion back to the original instant and refuses slots outside the upstream five-minute grid and 20-minute to ten-day window.
* Rumble's queue_data.json uses Studio metadata and News as the project's default category. Verify the Studio clock is Chicago time. The Rumble-Upload dry-run option transfers media before the final confirmation. This workflow uses only offline queue preparation.
* Use the series manifest for subtitles and separate first and pinned comments. Neither queue carries these fields. Browser authentication and live submission are outside this local preparation run.

## Blackhaven browser verification and offline YouTube rehearsal

Use the Windows uploader environment. Its YouTube rehearsal uses google-api-python-client 2.204.0 and the bundled YouTube discovery document. The local simulator handles every request in memory. It simulates a partial transfer and a 503, verifies the resumed byte stream by SHA-256 and exercises thumbnail handling for the full episode. Use standard Python with assertions enabled. The simulator has no live submission mode.

From the project root, verify the Google connection with the existing check-upload command above. To test saved manifests without refreshing their contents, run

```powershell
& tools/uploader-venv/Scripts/python.exe n8n/release-preparation/youtube_rehearsal.py deliverables/example-case/Long-form/upload-pack/release-manifest.json deliverables/example-case/Shorts/release-manifest.json
```

For a new batch, add --rehearse-youtube to run-podman.py. This runs the Windows rehearsal after Podman prepares the manifest. Elapsed times require a revised plan. Explicitly selected times and their offsets are preserved. Full-video rehearsals include available English captions and a simulated post-release comment. Shorts can supply a custom JPG. Frame selection is a fallback.

For the browser check, keep chrome://version, TikTok Studio home, TikTok Studio upload and Rumble Studio home open in Blackhaven Chrome Profile 1. Approve Chrome's debugging prompt for the connection if requested.

```powershell
& tools/uploader-venv/Scripts/python.exe n8n/release-preparation/browser_connections.py --user-data-dir "$env:LOCALAPPDATA/Google/Chrome/User Data"
```

The check verifies Chrome's profile directory and the two Donut Dispatch identities, uses TikTok-Uploader's existing-page adapter, and calls Rumble-Upload's dashboard lookup through a read-only Playwright bridge. It disconnects at exit. The bridge only supports element lookup. It cannot run a Selenium submission.

## Four-platform adapter checks

The Windows host reads the manifest after Podman finishes. Add --check-adapters to run-podman.py, or run this offline check from the project root. A blocked row returns an error after the remaining rows have been checked.

    & tools/uploader-venv/Scripts/python.exe n8n/release-preparation/release_router.py deliverables/example-case/Long-form/upload-pack/release-manifest.json deliverables/example-case/Shorts/release-manifest.json

The CLI has no live submission switch. The Python adapters can transfer media when explicitly enabled. Keep the n8n workflow local. No timers or automatic retries are installed.

- YouTube uses the existing DPAPI channel check and Google SDK. The initial insert includes private visibility and a future publishAt, so a real transfer also schedules release. The same SDK transfer runs in the offline rehearsal. Use one persistent receipt directory per installation. A pending receipt means check Studio before any retry. A saved video ID means the upload succeeded even if the thumbnail failed. See the full-video procedure below. Shorts use the supplied JPG cover and timed SRT.
- TikTok and Rumble verify Blackhaven Profile 1 and check their own Studio accounts independently. The TikTok adapter uses Playwright controls in the existing Studio session. It requires a complete inventory before transfer. Rumble-Upload verifies the dashboard and Playwright handles the form. The router defaults Rumble to News unless the row specifies a category. Both stop before final submission. Selecting a file already transfers it. Never use these preparation operations as a dry run.
- Instagram Login needs a valid token, professional user ID, required permissions and an explicitly supplied HTTPS video URL reachable by Meta. No hosting is configured. Create a container within 23 hours of release, retain its ID, and check status before separately authorizing publication within five minutes after the selected time. Reconcile uncertain outcomes in Meta before restarting. The adapter does not run a background scheduler.


## YouTube full video

Run the local test from the project root with the uploader environment. The rehearsal uses the Google SDK against an in-memory server and blocks socket connections.

    & tools/uploader-venv/Scripts/python.exe n8n/release-preparation/youtube_rehearsal.py deliverables/example-case/Long-form/upload-pack/release-manifest.json

The full-video adapter uses an explicit subtitle path or an adjacent SRT with the video basename. Check the reported cue count. Without either file it skips captions. It validates UTF-8, sequencing, timing, duration and a content hash. An authorized transfer would attach English captions and write the track ID beside the video receipt. Check Studio for processing or errors before release. The video schedule is submitted before captions, so a caption error does not stop a scheduled release.

The Google credential needs youtube.force-ssl for either action. Use youtube-readonly.py check-upload to inspect grants. The optional authorize-upload --captions-comments flow requires interactive consent and --url-file.

The adapter creates a local .comment.json job after successful preparation. No timer runs it. youtube_adapter.post_when_public(receipt) previews the job. A separately authorized execution checks release time, ownership, processing, visibility and audience before inserting one top-level comment. A .posted.json receipt prevents automatic reposts after an uncertain result. Inspect Studio before any manual recovery. Use the returned comment link and choose More > Pin, then confirm. Pinning is a YouTube UI action and can replace an existing pin. No automatic pin or pin verification is claimed.




## Offline TikTok and Instagram checks

Run from this directory with the uploader Python environment. Use a temporary output_manifest for a rehearsal to keep prior manifests intact.

    python run-podman.py CONFIG --tiktok-schedule SCHEDULE --tiktok-receipt RECEIPT
    python tiktok_rehearsal.py SCHEDULE RECEIPT --check-files

The first command runs n8n without networking. The second checks local video and cover paths on Windows. The optional TikTok node skips missing inputs when neither file is supplied. Direct Windows workflow imports look beside workflow.json for tiktok-schedule.json and tiktok-verified.json. A matching receipt holds the part. Missing or conflicting evidence also holds it for review. The historical receipt cannot prove current visibility or detect a changed video.

The Windows adapter checks Chicago time and uses paste, custom cover selection, and separate date and time controls. It stops before submission. A complete account inventory must be supplied separately before transfer. verify_studio_posts reads visible captions, Chicago times and Everyone visibility with bounded reloads. An incomplete view cannot authorize another upload. Keep the Studio home, empty upload and Posts tabs open for this check. Unexpected prompts require review.

Series preparation includes disabled Instagram previews with captions and in-range thumbnail offsets. Run python instagram_auth.py --check-unified separately on Windows for a read-only identity and permissions check. Preview timestamps do not schedule releases. Real API delivery still requires a Meta-accessible HTTPS video URL and explicit authorization.

## Instagram through Meta Business Suite

Use run-podman.py CONFIG --instagram-suite-folder SHORTS for an offline six-Reel handoff. The Windows stage reads the existing local release-manifest.json and instagram-offline-preview.json in SHORTS, checks media with ffprobe, and binds captions, video and cover files by part and SHA-256. The generated instagram-suite-drafts.json is local only. It contains no release dates and does not create Meta drafts.

For authorized transfers, use the Blackhaven Profile 1 session with an Instagram-only composer for donut_dispatch. Verify the existing Scheduled list against the separate instagram-suite-verified.json receipt before selecting any file. The prepare_composer helper expects a verified context and an empty individual Reel composer. It defaults to read-only. Explicit transfer selects local media immediately and stops before submission. Do not retry a partly completed transfer automatically.

On December 10, 2026 Meta disabled Save as draft for Instagram. Share now was the default. Only with explicit scheduling approval, choose Schedule, verify the Instagram target, Chicago date, hour, minutes and AM/PM, then use the final Schedule button. Reload Scheduled before retrying any uncertain result. Check the full caption, visibility and date on each row. Never infer approval from the test dates. The cover preview in the editor does not verify final grid cropping.

## Verified Instagram holds and Rumble local batches

The Instagram Suite stage now compares the six file and caption records with instagram-suite-verified.json. Existing entries stay on hold. No receipt permits an automatic retry. Verify the live Scheduled view in Chicago time and reload transient video labels before taking further action.

For a full episode and six Shorts, pass --rumble-case-folder CASE --rumble-series-manifest SERIES_MANIFEST to run-podman.py CONFIG. The offline stage uses ffprobe, hashes, and the Rumble-Upload model to validate one long video and six vertical Shorts. It writes rumble-batch.json with no dates. Keep this batch separate from the legacy scheduling queue.

The Windows prepare_rumble_private helper expects a verified Blackhaven Studio Content page, a batch item and an explicit live inventory review before transfer. It never accepts declarations or finishes the upload. Studio defaults to Public. Confirm Private individually. Rumble requires both a no-exclusive-agreement declaration and terms acceptance. Check the account, private visibility and saved entry after finishing. Never retry a pending form based on an empty library alone.

## Rumble verification after scheduling

The Windows stage of run-podman.py reads rumble-verified.json beside the batch. It holds matches and requires live inventory review for missing or conflicting evidence. An upload success message may precede Studio indexing. Check All Videos and reload Studio before any retry. The Studio Date column is the upload date. Use the saved posting time in America/Chicago and compare the scheduled-for field in All Videos. The historical receipt has no media hashes.

For a fresh observation verify Blackhaven Profile 1 and the Studio account @DonutDispatch first. Reload the All Videos page at https://rumble.com/account/content, evaluate the read-only rumble_status.js function there, and save its JSON return as rumble-status.json in the case folder. The runner compares this timestamped snapshot to the saved titles, links and schedules. It never opens Chrome automatically. Review unknown labels, absent rows or conflicting matches before acting. Pending monetization is independent of visibility. Never change a release or retry a transfer to resolve ad review.

Studio uses Create > Upload Video after the first upload. The preparation helper normalizes comma-separated tags, waits for a clean check and validates Chicago time. The helper never accepts terms, clicks Finish or changes saved releases. A live submission requires explicit authorization for that batch.

## Unattended Rumble jobs

Use tools/uploader-venv/Scripts/python.exe with run_rumble.py. Windows handles authenticated Chrome and starts the network-disabled rumble-workflow.json in disposable Podman. Chrome must already be connected through the Chrome DevTools CLI autoConnect session for Blackhaven Profile 1. Keep exactly one Studio Content tab and one All Videos tab signed in as DonutDispatch. The computer must be awake with Windows signed in and the local Podman machine running. Scheduled runs can catch up after a missed start.

- monitor CASE refreshes only All Videos, checks identity, reads fresh labels, and compares them by link and title with rumble-verified.json. Use install-rumble-monitor.ps1 -CaseFolder CASE -Hours 6 to install or update the read-only Windows trigger. Read rumble-monitor.json, rumble-health.json and rumble-events.log in the case folder. Logs are local. Capture failures preserve the prior report. Missing schedule labels after the expected release time do not prove publication. Unrecognized labels require review.
- check CASE screens the batch offline. simulate CASE also submits seven synthetic items to an in-memory driver. Neither mode can initiate a transfer.
- submit NEW_CASE --approval APPROVAL_FILE is the separate live entry point for a future explicitly authorized batch. It will select files and finalize scheduled releases without additional prompts. Never pass this option for testing. No recurring uploader is enabled. An existing verification receipt blocks the batch. The current package format is one full video and six Shorts, parts 0 through 6, category News. Use an independent folder for each batch.
- Approval must bind the lowercase SHA-256 of the exact rumble-batch.json bytes in batch_sha256, account DonutDispatch, license rumble_only, visibility scheduled, and schedule_by_part with all part numbers as strings and offset-aware future Chicago ISO timestamps on five-minute boundaries. authorize_upload, authorize_terms and no_exclusive_agreements must each be explicitly confirmed true for that job. No approval from a previous case carries over.
- The worker stores a lock and rumble-ledger.json before file selection. Never delete an uncertain record to force a retry. Inspect Studio and All Videos for delayed indexing first. A verified submission writes a receipt. The monitor task for the current case does not submit files or detect other case folders. No external notifications are sent.

The six-hour Windows monitor uses local code and n8n, with no AI model calls. It disables only its own matching scheduled task after one fresh verified observation reports Monetized for all seven distinct releases (parts 0 through 6). Pending, missing, rejected, stale or unknown observations never count as approvals. The final report and event history remain available. A dry run of stop-rumble-monitor.ps1 with -WhatIf checks the task identity without disabling it.

## YouTube paired title and thumbnail experiments

Use a local youtube-release.json configuration. In youtube_batch, only youtube_full may carry youtube_ab_test. Set mode to title_and_thumbnail and supply three ordered variants with title and absolute cover path. Pair A must match the primary upload. Podman mounts the three covers read-only. The manifest stores each pair and image hash. For a new test omit studio_observation until verified in Studio.

Confirm Advanced features, audience eligibility and the intended release time. In Studio choose Title and thumbnail, enter A/B/C, use Set test and Save, then reload View test report. Record video_id, scheduled_at, observed_on, advanced_features, state and ordered title/hash pairs from the verified setup. A scheduled private video can show waiting_for_public. Never release early to start a test. A changed pair, video ID or schedule requires review. Preserve a saved experiment and inspect its Studio report after release for running or completed status and the watch-time winner.

The read-only API verifier compares the sampled title with its own thumbnail. It leaves complete test configuration unverified because the API sample cannot establish all three Studio options. The offline workflow neither starts nor resets experiments.
