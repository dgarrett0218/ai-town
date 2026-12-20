# AI Town

A town of AI agents that works twice a day to help you make money as an Ohio content creator.

| District | Agent | What it does every run |
|---|---|---|
| Trend Scout | Scout | Reads the week's news about new ways creators earn money |
| Idea Lab | Sparky | Ranks the 5 best $0-to-start money ideas, each with a first step |
| Ohio Sports Arena | Scarlet | 2 vertical videos on today's top Ohio sports stories |
| National Sports Desk | Dash | 1 vertical video on the biggest national story |
| Kids Studio | Pip | 1 Short of the original kids series *Pip and Pickle* with real video footage, plus a full widescreen YouTube episode (about 4 minutes) every Sunday |
| Town Hall | Mayor | Your briefing: what's ready and what to do today |

It costs **$0**. The brain is Google Gemini's free tier, the voice is Microsoft Edge's free voices, and the town runs on GitHub's free scheduled jobs.

---

## Setup (about 15 minutes, on a computer)

### 1. Get your free Gemini key
1. Go to **aistudio.google.com** and sign in with a Google account.
2. Click **Get API key**, then **Create API key**.
3. Copy the key and keep it somewhere private.

> **Stay at $0:** never add a billing account or card to this Google project. Without billing, Google can't charge you. When the free requests run out, the town rests until the next run.

### 2. Get your free Pexels key (real footage for kids videos)
1. Make a free account at **pexels.com**.
2. Go to **pexels.com/api** and click **Your API key**. Fill in the short form (for the description, write something like "Kids learning videos").
3. Copy the key. Pexels footage is free to use, including in videos that make money.

### 3. Put the town on GitHub
1. Make a free account at **github.com**.
2. Click **+** (top right), then **New repository**. Name it `ai-town`, choose **Public** (free scheduled jobs and the free dashboard need this), then **Create repository**.
3. On the new repository page, click **uploading an existing file**.
4. Unzip `ai-town.zip` on your computer, open the `ai-town` folder, select **everything inside it** (including the `.github` folder; on a Mac press Cmd+Shift+. to see hidden folders) and drag it onto the page. Click **Commit changes**.

### 4. Give the town its keys
1. In your repository: **Settings**, then **Secrets and variables**, then **Actions**.
2. Click **New repository secret**. Name: `GEMINI_API_KEY`. Secret: paste your Gemini key. Click **Add secret**.
3. Do it again with Name: `PEXELS_API_KEY` and your Pexels key.

### 5. Turn on the dashboard
1. **Settings**, then **Pages**.
2. Under *Branch*, choose `main` and the `/docs` folder, then **Save**.
3. After a minute your 3D town is at `https://YOUR-USERNAME.github.io/ai-town/`.

### 6. Wake the town up
1. Click the **Actions** tab. If asked, click **I understand my workflows, go ahead and enable them**.
2. Click **AI Town** on the left, then **Run workflow**.
3. It takes about 5 to 10 minutes. After that it runs by itself at about 7 AM and 4 PM Eastern.

---

## Every day

1. Open your dashboard, or the GitHub app, and check the **Today** tab for the Mayor's to-do list.
2. Videos are in your repository under **Releases** (one per run). Download them on your phone.
3. Captions, hashtags and **sources** for each video are in the `outputs` folder, by date.
4. **Watch each video and check its sources before posting.** The agents only use real headlines, but AI can still get things wrong, and it's your name on the post.
5. Kids videos: on YouTube, mark them **Made for Kids** when you upload. Each one comes with a **fact check** note: read it and make sure the fact is right.
6. Kids videos also tell you which clips were used. Keep "Video footage from Pexels" in the description: Pexels asks for credit.

## Making the kids videos even better

- Every scene shows real footage of what Pip and Pickle are talking about, with the talking character in the corner.
- Pip and Pickle each have their own voice. You can change them in `town/config.json` under `kids_voices`.
- The single biggest upgrade: record the lines yourself (the script is in each video's notes). Your own voice makes the channel feel real and helps it get paid.

## Getting paid: what to know

- **YouTube won't pay for mass-produced AI videos.** It looks at the whole channel. Adding your own voice, face, or reactions to the best videos makes a big difference. The Kids Studio sticks to one original series for this reason.
- **No game footage or league logos** in sports videos: they get taken down. The town makes takes, stats and graphics instead.
- The Idea Lab's top idea is often the fastest money (like local sponsors). Ad money from TikTok and YouTube takes months.

## Changing the town

Everything adjustable is in `town/config.json`: teams to follow, how many videos per run, voices, the kids series name and story. Edit it right on GitHub (pencil icon) and commit.

## Try it without a key

On a computer with Python and ffmpeg:
```
pip install -r requirements.txt
TOWN_PRACTICE=1 python -m town.run
```
It runs the whole town with sample answers and puts the videos in `out/videos`.
