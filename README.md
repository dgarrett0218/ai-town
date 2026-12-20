# AI Town

A town of AI agents that works twice a day (about 7 AM and 4 PM Eastern) to help you make money as an Ohio content creator. It costs **$0**.

| District | Agent | What it does |
|---|---|---|
| Ohio Sports Arena | Scarlet | 2 videos per run on the freshest Ohio stories (Buckeyes, Browns, Bengals, Guardians, Reds, Cavs, Blue Jackets, Crew, FC Cincinnati, Bearcats) |
| National Sports Desk | Dash | 1 video per run on the biggest national story, with an Ohio angle when it fits |
| Kids Studio | Nana | 1 *Nana and Berry* Short per run (a banana and a strawberry, real footage, tiny story each time), plus a full widescreen episode on Sunday mornings |
| Ad Studio | Maddie | Mornings: finds 2 Ohio businesses in the news, makes each a sample ad and a message you can send to pitch them |
| Trend Scout | Scout | Mornings: new and changing ways creators make money |
| Idea Lab | Sparky | Mornings: the 5 best $0-to-start ideas, scored out of 25 |
| Game Studio | Trivia Tim | Afternoons: writes the Daily Sports Quiz (NFL, NBA, MLB, NHL, college, UFC, boxing, golf, fantasy) from that day's approved-source stories, every answer checked against its story |
| Problem Hunter | Hunter | Afternoons: what people complain about on Reddit and in the news, turned into a guide to sell, an upgrade to pitch, an invention idea and a video hook |
| Manager | Coach Sauce | Mornings: your personal TikTok manager for @devgot2muchsauce. Daily must-dos, what to post and when, a hook, one experiment, and what to avoid. Calls you out when you go quiet |
| Bank | Goldie | Mornings: which paid upgrades are worth it and in what order. Free upgrades only until you earn money |
| Coach | (built in) | Learns from your real view counts and pushes every district to beat your best result |
| Mr. Do-It-All | (his own hut) | Your middleman business for any home job in Columbus. Every job gets 3 options: Budget, Best Value and Premium, plus a call script and a text for the customer |
| Town Hall | Mayor | Your briefing: what to post first, and the "next level" goal |

## Where sports stories come from

**Only ESPN, Bleacher Report, NFL.com, NBA.com and MLB.com.** ESPN and MLB.com are read from their own news feeds. Bleacher Report, NFL.com and NBA.com are read through Google News limited to that one site, and every story is checked again: anything not published by one of those five is thrown away. Only stories from the last 36 hours are used (24 for national), newest first, and a story is never used twice. If a video can't show which approved story it came from, it isn't made. Every sports video shows its source on screen and lists the links in its notes.

## Show formats (so the videos aren't generic)

Sports videos (all sports: NFL, NBA, MLB, NHL, college, UFC, boxing, golf and fantasy) rotate through six formats: **Hot Take, By the Numbers, What Nobody's Saying, Report Card, Overreaction or Not?, 60-Second Catch-Up**. Each video gets a badge, the team's own colours and a real stock-footage background. The Coach uses more of whatever gets you the most views, and always mixes in one fresh format so the town keeps learning.

## Your AI budget (so it never runs out early)

In `town/config.json` → `brain`:
- `daily_ai_requests` (20): the most requests the town sends to Google per day.
- `morning_share` (0.5): the morning run may only use half, so **the afternoon run always has its half**.
- `seconds_between_calls` (20): the town works slowly on purpose.

Every request counts, retries included. Districts run in priority order (see `schedule` in the same file); if a run's share runs out, the last districts rest until the next run, and the Mayor still writes a briefing without AI. The dashboard shows how much was used today.

---

## Setup (already done if your town is running)

1. **Gemini key** (free): aistudio.google.com → Get API key → Create API key. Never add billing to that Google project.
2. **Pexels key** (free, real footage): pexels.com/api → Your API key.
3. **Pixabay key** (free, optional, more footage): pixabay.com/api/docs → sign in → your key is shown on that page.
4. **GitHub**: upload this folder to a public repository.
5. **Secrets**: repository Settings → Secrets and variables → Actions → New repository secret. Add `GEMINI_API_KEY`, `PEXELS_API_KEY` and (optional) `PIXABAY_API_KEY`.
6. **Dashboard**: Settings → Pages → Branch `main`, folder `/docs`, Save.
7. **Start**: Actions → AI Town → Run workflow.

## Your games website (Sauce Sports Games)

At **https://dgarrett0218.github.io/ai-town/games/**:
- **Daily Sports Quiz**: new every afternoon, written from that day's ESPN, Bleacher Report, NFL.com, NBA.com and MLB.com stories (UFC, boxing, golf and fantasy included). Every answer links to its story, and questions that fail the checks are thrown out.
- **4th & Ohio**: an original play-calling game. Read the defense's tendencies, call the play, get graded. Same 5 snaps for everyone each day, new at midnight. Tested over a year of simulated days: reading the defense beats guessing.
- Players get streaks and a score they can copy and share.

**Make money with it:** sell the "Presented by" spot to local businesses. When someone pays, open `town/config.json` → `games` → `sponsor`, set `"active": true` and fill in `name`, `message` and `link`. It shows on every game with a "Sponsor" label. The Advertise page sends businesses to your Beacons link. Maddie's sample-ad pitches now offer the sponsor spot too.

**Grow it:** play the daily games on TikTok and on your LIVEs ("Can I beat today's quiz?"). It's 100% safe LIVE content, and every share brings players back to the site.

## How the town is organized

Each district does only its own job and hands the Mayor its **best 3 finds**. The Mayor walks the town, compares everything and picks the **top 3 that matter most today** (most likely to make money soon, for the least cost). You see his picks at the top of the Today tab.

## Shirt Studio (Etsy shirts, $0 up front)

Every afternoon the Shirt Studio designs 3 shirts for Ohio sports fans and makes print-ready files (4500 x 5400, transparent), one for light shirts and one for dark shirts. Find them in the **Shirts** tab of your town.

1. Make a free **Printify** (or Printful) account and connect it to a free **Etsy** shop (Etsy charges about $0.20 per listing).
2. In Printify, pick a shirt, upload the print file, paste the Etsy title and tags from the Shirts tab, and publish.
3. Printify prints and ships only when someone buys, so you never pay up front.

**Trademark rule:** designs that mention a team, player, league, school or brand are thrown out automatically. Never add a logo yourself.

## Game days (Ohio Sports)

- **Game watcher:** every 30 minutes (about 11 AM to 1 AM), a free check of ESPN's scoreboard. When an Ohio game ends, it writes your postgame Film This script right away and publishes a release called "Postgame script ready", so the GitHub app pings your phone (turn on notifications for Releases: open the repo in the GitHub app, then Watch, then Custom, then Releases).
- **Game night LIVE kit:** on Ohio game days, the morning run makes a LIVE plan: run of show, talking points, polls and stakes. Camera on you, never the broadcast.
- **Dev's Picks:** your pick for every Ohio game, graded automatically from the final score. The record shows on your Today tab.
- **Weekly shows:** Monday Report Card, Truth or Trash Tuesday, By the Numbers Wednesday, Dev's Picks Thursday, Friday Overreaction, Buckeyes Saturday, Sunday Game Day. Game mode beats the show when there's a game. Change them in `town/config.json` → `ohio_sports` → `series`.
- **Post everywhere:** every Film This script comes with captions for TikTok, YouTube Shorts, Instagram Reels and Facebook Reels.

## Hook Lab (what openings are blowing up)

Every morning, with no AI request, the town checks the latest videos on big sports YouTube channels (list in `town/config.json` → `hook_lab`) and finds the outliers: videos with 2x or more of that channel's normal views. The sports desks study how those videos open, and you see them in the **Ideas** tab.

## Film This + the AI Editor

Each run, the sports desk writes a 60 to 75 second script for you to read to camera, with the source of every fact and 3 to 5 graphics (CARD, COUNT, VS, LIST). Download the FILM-THIS file from `outputs/`, save it next to your clip with the same name, and the AI Editor on your PC adds the graphics.

## Skills (each district's instructions, in plain English)

Every district reads its own small file in `town/skills/`: its goal, its quality bar (what a good result must have) and how much freedom it gets. `_voice.md` describes how you talk, and the sports desks, Coach Sauce, Ad Studio and Shirt Studio read it before writing.

To change how a district works, open its file on GitHub, tap the pencil, change the words and commit. No code needed. Changes count from the next run.

## Three brains

- **Lite** (gemini-flash-lite) does the simple jobs: Trend Scout, Ad Studio, Bank, Game Studio and Shirt Studio. It has its own daily budget, so it doesn't eat the main one.
- **Main** (gemini-flash) does everything else.
- **Top** (gemini-pro) is tried for the Mayor's final picks. If Google's free tier says no, the Mayor uses the main brain and the town waits 7 days before trying again.

## Mr. Do-It-All (your middleman business)

**Customers:** they call or text your business number, or scan the QR code on your card. It opens **https://dgarrett0218.github.io/ai-town/doitall/**, where they describe the job and send it to you.

**You, for each job (from your phone):** open your repository's **Issues** tab → **New issue** → **New Do-It-All job**. Fill in the service, neighborhood and details, then submit. Within a few minutes Mr. Do-It-All comments with:
- 3 options (Budget, Best Value, Premium) with estimated costs, what each gets you and what to watch out for. Real Columbus businesses are linked when Google Search is available; otherwise you get a Google Maps search for the right kind of pro in that neighborhood.
- Questions to ask every pro, and red flags.
- A call script for the pro (it asks for your 10% referral fee) and a text to send the customer.

**Privacy (important):** your issues are public. Put only the service, neighborhood and details there, never the customer's name, phone number or address. Mr. Do-It-All also blanks out anything that looks like a phone number or email.

**Limits:** up to 5 jobs a day (`max_jobs_per_day` in `town/config.json` → `doitall`), separate from the town's daily budget.

**Your business number:** get a free Google Voice or TextNow number, then put it in `town/config.json` → `doitall` → `phone`. The request page then shows Text and Call buttons. Add it to your business card too (double-click the placeholder on the card).

**Getting paid:** agree the referral fee with each pro in writing (a text is fine) before you send them a job. Check whether Columbus or Ohio has any rules for home-improvement referrals, and always tell customers you may get a referral fee (the request page already says so).

## Ideas for next time (saved so we don't forget)

- **Interactive games, not just pick-and-reveal:** in 4th & Ohio, let players make their read during the play (watch the defense move after the snap, then click which receiver to throw to).
- **A game for every sport:** baseball (call the pitch, read the count), hockey, boxing and UFC (pick the strategy each round), golf, and fantasy (start/sit, draft duels).
- Dev can send reference videos of games he likes.

## Get Coach Sauce on your phone (free)

1. Install the **GitHub** app and sign in.
2. Open your **ai-town** repository → tap **Watch** (the eye icon) → **Custom** → turn on **Releases** → Apply.
3. In the app's settings, allow notifications.

Every morning, when the town publishes your videos, you get a notification. The release notes open with Coach Sauce's game plan.

Keep his info fresh: every week or two, update your followers, likes and drafts in `town/config.json` under `tiktok`.

## Going LIVE safely (your warning)

Your warning came from showing NFL broadcasts on LIVE. **Never show or play a game broadcast**, not even the audio. The growth came from *you* being live with Ohio fans during games, and you can keep that: watch-alongs with just your face and chat, a score or stat graphic instead of the game, pre-game and post-game Ohio talk, 2K streams with Ohio-team builds. Check *Settings → Account → Account status* in TikTok to see exactly what the warning was for.

## Every day

1. Open your dashboard and read the **Today** tab: what to post first, and the next-level goal.
2. Download videos from your repository's **Releases** page.
3. Each video's notes (in `outputs/<date>/`) have the caption, hashtags, sources and a **before-you-post checklist**.
4. **Always**: watch the video, check the facts, and turn on the AI-content label when you post (TikTok: "AI-generated content"; YouTube: "Altered or synthetic content" when anything looks realistic). Kids videos: set "Made for kids".
5. **Record your results** so the town gets better: open `docs/results.csv` on GitHub, click the pencil, and add a line per posted video: `title,platform,views,likes` (copy the title exactly from the dashboard). Example: `Browns rookie just made history,TikTok,4200,310`

## Sample ads, problems and the Bank

- **Sample ads**: never post them publicly. Send the video privately with the message in its notes.
- **Problem Hunter**: every day it picks ONE niche (like "Temu phone accessories" or "CVS store brand products"), reads what people complain about on Reddit, and gives you the top problems, a guide you could sell, an upgrade to pitch, the better version of the product, and a video hook. Change the niche list in `town/config.json` → `problem_hunter` → `niches`.
- **Bank**: when you earn money, change `"earned_so_far": 0` in `town/config.json`. Goldie then suggests upgrades within 30% of it. Always check real prices.

## Do I need any plugins?

No. Everything runs on GitHub for free. Handy free extras: the **GitHub mobile app** (download videos on your phone), **CapCut** (quick edits), **OBS Studio** (screen-record your dashboard for "AI town" videos), and your **AI Editor** folder for videos of you talking.

## Try it without keys

```
pip install -r requirements.txt
TOWN_PRACTICE=1 python -m town.run
```
