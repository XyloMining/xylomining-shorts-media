# Runbook for Claude sessions (XyloMining Shorts)

This repo is the whole pipeline. A weekly Claude session builds a week of Shorts, and Metricool publishes them.
Metricool tools only exist inside a Claude session, so scheduling is done by you (Claude) following this runbook.
Never schedule anything the user has not approved. Never claim a step worked without checking its output.

## NOTE (18 Oct 2026): publishing moved from Metricool to Buffer
- Buffer org `6ad38249b692c4ab06ad53ec`; channels YouTube `6ad382fe778b240e2f3a0081`, TikTok `6ad3833b778b240e2f3a0347`, Instagram `6ad3cd59778b240e2f3e1aff` (Reels: metadata type reel, shouldShareToFeed true, isAiGenerated true; caption = title, body, "Link in my bio.", disclosure, hashtags; branded-content toggle cannot be set via Buffer). Posts 1-7 (all 7 days) are scheduled there (ids in `state/buffer_posts.json`), Mon-Fri 18:00, Sat-Sun 11:00 Sydney, same video and time on all three channels.
- Use `mcp__Buffer__create_post` (mode customScheduled, schedulingType automatic, video asset = raw GitHub URL, YouTube metadata title + categoryId 28, TikTok metadata title + isAiGenerated true). Check `list_posts` for duplicates first.
- Buffer free plan: 10 scheduled posts at once PER CHANNEL (verified: an 11th org-wide post was accepted), so up to 10 videos ahead; 7 a week fits. Buffer has no best-time API; times are fixed at 18:00 unless the user sets others.
- Buffer cannot set TikTok's "branded content" toggle; the caption carries the referral disclosure.
- Metricool account and all its posts were deleted by the user on 18 Oct 2026. The Metricool sections below are legacy and the Metricool ids in the DB are dead. 
- Schedule is all 7 days (config.yaml); `queue`/`mark-scheduled` still describe Metricool and have not been reworked for Buffer.

## GoMining reference skills
- `.claude/skills/gomining-*` holds the vendor's 16 GoMining skills (SKILL.md plus references/), vendored from github.com/gomining-ai/gomining-agent-skills. Read the matching one when researching a topic for scripts or the content bank (Skill tool, or open the files).
- They are vendor material, not verified facts: copy a claim into `facts/facts.md` with a source URL before any script uses it. Never use ROI/APR examples, price snapshots or dollar figures from them.

## Session start (every time; the sandbox is fresh)
1. `pip install -r requirements.txt --break-system-packages` then `python -m yt_auto setup` (downloads ~350 MB narration model from GitHub) then `python -m yt_auto doctor`.
2. `python -m yt_auto status` to see what is already built/scheduled. State lives in `state/shorts.db` (committed).

## Automation split (GitHub Actions + one message)
- `.github/workflows/weekly-build.yml` runs every Friday evening (Sydney) and also on demand: it builds up to 7 future Shorts, stages approved ones under `videos/`, and commits `state/` + `log/`. Content comes from the bank first, then Gemini (repo secret `GEMINI_API_KEY`).
- The user then sends ONE message ("schedule this week's Shorts"). In that session do only: `git pull`, `python -m yt_auto queue`, schedule each item in Metricool (step 3 below), `mark-scheduled`, `persist`. No need to render anything or download the model.
- Failed workflow runs email the repo owner (GitHub default). If the user reports one, read the run log with `gh run view --log-failed` if permitted.

## Weekly flow (manual / first-time version)
1. **Content bank**: doctor warns when fewer unused items than `pipeline.buffer_slots` remain. Write more in the same JSON shape as `content_bank/claude_week1_2.json`
   (see `python -m yt_auto bank-prompt 14`), using ONLY claims in `facts/facts.md` (add sourced facts there first). Save to a file and run `python -m yt_auto bank-import FILE`; fix whatever it rejects.
2. `python -m yt_auto run` builds up to `buffer_slots` future slots (script, Kokoro narration, 1080x1920 video, thumbnail) and pushes approved ones to `videos/`.
   The first `approval.required_count` (3) videos are held as `pending_approval`. Send the user the videos (SendUserFile) and wait for explicit approval, then `python -m yt_auto approve all` and `python -m yt_auto run` again.
3. `python -m yt_auto queue` prints one JSON object per (staged post, network): `network` is `youtube` or `tiktok` (config `metricool.networks`). Same video, same slot, separate Metricool post per network
   (TikTok gets a short caption; YouTube gets the full description with link, disclosure and sources). For EACH item:
   a. Call Metricool `getScheduledPosts` for that day (brand from config `metricool.blog_id`, timezone Australia/Sydney). If a post for the same network with the same title or time already exists, skip creating it and `mark-scheduled` with its id/uuid.
   b. Call `createScheduledPost` with `blogId`, `date`, and `info` (the item's `info` object as a JSON string, unchanged).
   c. On success run `python -m yt_auto mark-scheduled ID --network youtube|tiktok --metricool-id ... --uuid ... --url PLANNER_URL`. On error, report it verbatim; do not retry blindly.
      A failure on one network must not block or duplicate the other: the post stays `staged` until every network is done, and `queue` re-lists only what is missing.
4. `python -m yt_auto persist` so the next session sees the state. Report: what is scheduled (title + local time), anything failed, anything waiting for approval.

## Running experiment: title-only YouTube Shorts (set by the user, 1 Nov 2026)
Alternate days (2, 4, 6, 8, 10, 12, 14 Nov) go to YouTube with NO description (Buffer text empty, metadata title + categoryId 28); the other days keep the full description. Details, post ids and how to compare are in `state/experiments/no-description.json`. When scheduling posts 27 (10 Nov) and 24 (12 Nov), leave the YouTube text empty. TikTok and Instagram are unchanged. Review on or after 17 Nov: compare views at equal video age, not totals. Do not widen or end the experiment without the user.

## Sunday report
Use Metricool `getAnalyticsAvailableMetrics` (network youtube) then `getAnalyticsDataByMetrics` for the last 7 days, write `data/metrics.json` as rows keyed by `title`
(views, engagedViews, averageViewDuration, averageViewPercentage, likes, comments, subscribersGained as available), run `python -m yt_auto report`.
Link clicks and "viewed vs swiped away" are not available via API; say so. Never delete or re-upload underperformers.

## Pause / hold
`python -m yt_auto pause` stops new builds. To hold already-scheduled posts, call `updateScheduledPost` with the full original content and `draft: true`; resume reverses it.

## Rules that must not be broken
- No profit promises, no invented results, no claims outside `facts/facts.md`. The validator enforces banned phrases and dollar figures.
- The referral link always carries the disclosure (added by code in the description; TikTok gets the same disclosure and is flagged as third-party commercial content plus AI-generated content, see config `tiktok`).
- Uploaded media URLs must be public raw GitHub URLs under `media.raw_base`; GitHub Releases are blocked for these sessions, so media is committed under `videos/`.

## Video style rules (set by the user, 18 Oct 2026)
- Money in narration is spoken in words ("4 dollars and 30 cents") but captioned as "$4.30"; `render.py` merges "N dollars and M cents" into "$N.MM" automatically.
- Dollar figures are only allowed if they appear in `personal_results` (config.yaml). Personal-results videos always say they are the creator's own numbers, not typical, and can be lower.
- `tts.clause_sync: true` synthesises clause by clause so caption timing is measured (off by default; the dashboard Short was built with it). Scenes may carry `"image": <path>` (screenshot) and an item may set `"style": {"bg": "aurora"}`.

## Daily site update (set by the user, 28 Oct 2026; Instagram/TikTok now automatic from 29 Oct)
Instagram and TikTok posts and stats are fetched automatically once a day at 10:00 Melbourne time (23:00 UTC; shifts to 09:00 local when daylight saving ends on 4 Apr 2027, change the cron hour then) by `.github/workflows/refresh-buffer.yml` in the live repo (`/home/claude/xylomining.github.io`) using Buffer's API (repo secret `BUFFER_API_KEY`; endpoint https://api.buffer.com, Bearer key; Buffer API keys cannot be scoped, treat as full access). It runs `scripts/buffer_sync.py`, merges into `postsig.json`/`poststt.json`, rebuilds `stats.json` and writes `data/buffer_sync.json` (ok/error/counts: read this first if the user reports a failed run, run logs are not readable from the sandbox). So the daily message no longer needs me for those two platforms. When the user does send one, do only what automation cannot:
1. `git pull --rebase` in the live repo. Put follower numbers the user gives (Buffer has none) into `data/followers.json` (instagram, tiktok, x, reddit, redditKarma), and add any X posts they paste to `postsx.json` (rows {id "x-<status id>", platform "X", title (short), url, date, views, likes, comments}; merge by id, counts never go down).
2. `node scripts/fetch-stats.mjs` (merges every per-platform file into `stats.json`; Reddit karma shows on the Reddit row only and is not in total likes), commit, `git pull --rebase`, push to main. Data files only: site code changes still wait for "publish".
Manual fallback if the automation is down: `mcp__Buffer__list_posts` (org above, channels Instagram + TikTok, status sent, includeMetrics, first 50) + `execute_query` for each post's `externalLink`, save both, run `python3 scripts/buffer_to_json.py LIST_RESULT LINKS.txt`.
`postsyt.json` and `postsrd.json` come from the `refresh-posts` workflow (YouTube/Reddit are blocked in the sandbox, so do NOT run `scripts/fetch-posts.mjs` here). All `posts*.json` files are growing data sets: nothing is removed and counts never go down. The site shows each platform's top post (most views, then likes) plus its 5 most recent. Buffer metrics lag by about a day. Stories and untitled posts are skipped.

## Publishing the site ("publish")
The live repo (`/home/claude/xylomining.github.io`, GitHub XyloMining/xylomining.github.io) has a manual workflow, Actions > "Publish site" (`.github/workflows/publish-site.yml`, logic in `scripts/publish-from-source.sh`): it builds the source repo branch (default `feature/stats-page`), copies it over the live site, and saves the previous live site as the next `backup-N` branch first (no backup if nothing changed). It never overwrites `stats.json`, `articles.json`, `prices.json`, `posts{yt,rd,ig,tt,x}.json` or `sitemap.xml` (sitemap is hand-edited on the live repo). Use the "dry run" input to preview. The user can run it themselves; when they say "publish" in a session you can do the same steps by running the script locally with BUILD_DIR set to the source repo's `dist/client`.

## Long-form video (set 11 Nov 2026)
The long-form (Honeygain vs GoMining vs GPU mining) is now planned for Thu 10 Dec 2026 (moved from Sun 6 Dec by the user on 28 Nov); the user gives the final date and data on 7 Dec, and it goes out at 07:00 Sydney (set by the user on 28 Nov), about 15 hours before that day's 22:00 Short. It is an extra video and never replaces a Short: the 10 Dec Short (post 53) stays scheduled as normal. GoMining rewards are taken as BTC payouts through the capture period, per the user.

## Supplied voice-over (ElevenLabs "Blake", set 10 Dec 2026)
Voice: ElevenLabs "Blake - Brand & Promo Voice" (voice id M4FiuEOcSLrYgftiXoq9; user confirmed commercial use is allowed). Audio is generated through the ElevenLabs connector in a Claude session; the connector cannot hand files to the sandbox, so the user downloads each take and commits/sends it. Put it at `voiceovers/<video folder name>.mp3` (Shorts: the slot folder, e.g. `2026-12-11_1800`; long-form: its output folder name). `yt_auto.tts.synthesize` then uses it instead of Kokoro: one file per video, cut into scenes at the pause nearest each scene's word-count position (ffmpeg silencedetect); no master filter is applied. Captions are timed by scene, so keep a clear pause between scenes when generating (e.g. blank line between scene texts). Free plan = 10,000 characters/month. No API key is stored anywhere.

## Channel outro (set 10 Dec 2026)
Spoken sign-off made by the user in ElevenLabs with Blake (17 s: "I post new videos every day, breaking down crypto, mining, and how to make your money work for you! If you found this video useful, hit the like button, subscribe, and turn on notifications... Understand your crypto. Make SMARTER moves!"). `voiceovers/outro.mp3` is the LONG-FORM outro (build_longform sets it). Shorts use the same file (config `tts.outro_file`) but ONLY for slots dated on or after 1 Jan 2027 (`tts.outro_start_date`, user decision 10 Dec 2026); Shorts before that date are built without it. `video.max_seconds` was raised from 45 to 75 for the 17 s outro (user OK). Files are committed so GitHub Actions builds get them. When that file exists, `yt_auto.tts.synthesize` appends it after the last scene (loudness-normalised) and keeps the last scene on screen for it (Shorts: the CTA card; long-form: the QR panel). Remove or rename the file to stop using it. Shorts already built/scheduled are unchanged; only builds after the file is added get it. Path set by config `tts.outro_file`.

## Long-form #2: GoMining AI miner (set 16 Dec 2026)
Topic: first AI miner (1 TF, NEAR AI 30-day deal, rewards in USDC, created 16 Dec 2026; the screen-recording Short is scheduled for 21 Dec). Release: Fri 1 Jan 2027 US time (user decision 16 Dec), so it covers about 2 weeks of payouts, not 30 days: say "2 weeks" in title and script. Suggested time 10:00 AM US Eastern = 02:00 Sat 2 Jan Sydney (not confirmed by the user). Needs the user's payout screenshots/exports to about 30 Dec. ElevenLabs free credits reset Sat 26 Dec ~09:17 Melbourne, so generate the voiceover after that. Long-form always gets the outro. Same rules as the first long-form: only the user's own numbers, "not typical, can be lower" disclaimers, no profit claims, referral disclosure.

## Content plan from 1 Jan 2027 (set by the user, 18 Dec 2026)
- YouTube: long-form videos every TWO weeks (twice a month), on Fridays US morning (user chose Fridays 18 Dec; 1 Jan 2027 is a Friday): 1 Jan, 15 Jan, 29 Jan, 12 Feb, ... Time suggested 10:00 AM US Eastern = 02:00 Saturday Sydney (not confirmed). Each long-form gets at least 6 related Shorts on YouTube (more is fine, post several a day). NO standalone daily Shorts on YouTube from 1 Jan 2027 (Shorts already scheduled up to 31 Dec stay). Between long-forms YouTube only carries Shorts related to the latest long-form.
- Voice-over: Blake for long-forms, max 5,000 characters per long-form (free ElevenLabs plan = 10,000/month, resets on the 26th ~09:17 Melbourne, so two long-forms fit per billing month: 1 Jan + 15 Jan fall in 26 Dec-25 Jan, 29 Jan + 12 Feb in 26 Jan-25 Feb). Check usage with account_get_usage before generating. The user's outro file is pre-made and costs nothing.
- Related Shorts are cut from the long-form (user's own footage and numbers, captions in time, no new voice-over) so they cost no ElevenLabs credits.
- TikTok and Instagram: keep the daily bank Shorts at 22:00 Sydney as now AND (user: "add on top") also get the long-form clip Shorts. Problem raised by the user: Buffer free plan allows only 10 scheduled posts per channel, which fills quickly (about 14 bank Shorts + 6 clips per fortnight). User decision 18 Dec 2026: ROLLING BATCHES. Each session, list_posts per channel, count scheduled posts, and top each channel up to 10 (oldest-first by date, never past the cap); the user messages every few days to trigger it. Posts are added in date order, daily bank Shorts first, long-form clip Shorts slotted on top; do not drop or move bank Shorts to make room without asking.
- From 1 Jan the three channels no longer carry the same video. YouTube posts are the long-form (Buffer YouTube metadata type regularVideo) and its related Shorts.
- Every long-form and related Short still follows the rules above: only the user's own numbers, "not typical, can be lower" disclaimers, no profit claims, referral disclosure.

## YouTube is manual from 1 Jan 2027 (user decision, 19 Dec 2026)
The user uploads the long-forms AND their related Shorts to YouTube himself (YouTube views on Shorts lag the long-form). Do NOT schedule anything on the YouTube Buffer channel from 1 Jan 2027; Shorts already scheduled up to 31 Dec stay. Buffer stays in use for TikTok and Instagram only, so their 10-post caps are no longer shared with YouTube clips.
For each long-form and each related Short, write a paste-ready text file at `youtube_text/<video name>.txt` (title, description with referral link + disclosure + sources, hashtags; Shorts get #Shorts) and send it with the video. Same rules as above: own numbers only, "not typical, can be lower", no profit claims, referral disclosure.
