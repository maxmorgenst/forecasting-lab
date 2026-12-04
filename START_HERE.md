# START HERE — 20 minutes, $0, no credit card, no coding

## What you'll have at the end
A public web page (like `https://YOURNAME.github.io/forecasting-lab/`) that updates itself every day.
Each day, a free robot on GitHub picks a few real prediction-market questions, records the crowd's odds, and later records what actually happened.
It uses **no AI and no API keys** in this setup, so it cannot spend money.

**You're finished when all three are true:**
1. The Actions tab shows a **green tick** next to "Daily lab run".
2. Your web page says "Updated" with today's date and shows a question count (about 5 after day one).
3. Tomorrow the count has grown (about 10) without you touching anything.

Then you stop. That's the whole project for now.

You need: a computer, an email address, about 20 minutes. Take the steps in order.

---

## Step 1 — Make a free GitHub account (3 min)
1. Go to **github.com** and click **Sign up**. Use any email. Pick a username (it becomes part of your page's web address).
2. Verify your email when GitHub asks.
✅ You can see your GitHub home page.

## Step 2 — Create the project's home (2 min)
1. Click the **+** at the top right, then **New repository**.
2. Name: `forecasting-lab`
3. Choose **Public**. (Public repositories get unlimited free automation. Everything in it is harmless: no passwords, no keys. Anyone could read the code and the forecasts.)
4. Leave every other box alone. Do **not** tick "Add a README".
5. Click **Create repository**.
✅ You see a page saying "Quick setup" with a link "uploading an existing file".

## Step 3 — Upload the files (5 min)
1. Unzip `collective-lab.zip` on your computer (double-click it). You get a folder called `collective-lab`.
2. On the GitHub page, click **uploading an existing file**.
3. Open the `collective-lab` folder. Select **everything inside it** (Ctrl+A on Windows, Cmd+A on Mac) and drag it into the GitHub page. (Dragging whole folders works in Chrome, Edge, Safari and Firefox.)
4. Wait for the list of files to finish loading. Scroll down and click **Commit changes**.
✅ Your repository page now lists folders named `collective`, `docs`, `tests`, `workflow-file` and files like `config.json` and `START_HERE.md`.

## Step 4 — Add the automation file (3 min)
This is the one file that makes the daily robot run. You'll copy and paste it on GitHub (no hidden folders to hunt for).
1. In your repository, click the folder **workflow-file**, then the file **daily.yml**.
2. At the top right of the file box, click the **Copy raw file** icon (two overlapping squares).
3. Go back to the repository's main page. Click **Add file → Create new file**.
4. In the name box at the top, type exactly: `.github/workflows/daily.yml`
   (When you type each `/` GitHub makes a folder. You'll see the path build up.)
5. Click in the big text box below and paste (Ctrl+V / Cmd+V).
6. Click **Commit changes…** (green button, top right), then **Commit changes** again in the pop-up.
✅ The page now shows a path like `forecasting-lab / .github / workflows / daily.yml`.

## Step 5 — Turn on your free web page (3 min)
1. Click **Settings** (top row of your repository, far right).
2. In the left sidebar click **Pages**.
3. Under "Build and deployment", set **Source** to **Deploy from a branch**.
4. Under "Branch", choose **main** and, in the second box, **/docs**. Click **Save**.
5. Your web address appears at the top after a minute or two. Write it down.
✅ You have an address like `https://YOURNAME.github.io/forecasting-lab/`.

## Step 6 — Press the button (3 min)
1. Click the **Actions** tab. If you see a green button saying "I understand my workflows, go ahead and enable them", click it.
2. In the left list click **Daily lab run**.
3. Click **Run workflow** (right side), then the green **Run workflow** button.
4. Wait about a minute and refresh. An orange dot means working; a **green tick** means success.
5. Wait 2–3 more minutes, then open your web address from Step 5.
✅ You see "Forecasting lab — live track record", the date, and a question count.

If you get a **red X** instead, don't worry: click it, click the red step, and copy the text. Paste it to me and I'll fix it. Common first-time cause: Settings → Actions → General → "Workflow permissions" → choose **Read and write permissions** → Save, then press **Run workflow** again.

---

## After that: what you actually need to do
- **Nothing, day to day.** GitHub emails you if a run fails. One red X now and then is normal (Manifold can be briefly down).
- **Once a month (2 minutes):** open your page and check "Updated" is within the last couple of days. Glance at "Latest questions the lab picked" and make sure they look like sensible questions.
- **If runs stop appearing:** GitHub can pause scheduled jobs on quiet repositories. Actions tab → Daily lab run → enable it again. (The lab writes a log row every day, which should keep the repository active, but I haven't been able to confirm that.)
- **If you get red X emails three days in a row:** paste me the error text.

## What the page shows (plain English)
- **Market**: what the crowd on Manifold thought the odds were.
- **Outcome**: what actually happened.
- **AI** column: empty for now. AI is off, on purpose.
- **How questions are selected**: why each question was picked or skipped. Any results apply only to this kind of question (recent, yes/no, popular, closing in 1–2 months).
- Until about 30 questions have resolved, every number is labelled as noise. Believe the labels.

## Why this positions you well to wait on everything else
**What it gets you, for free:**
- **Proof the machine runs by itself.** The main technical risk is whether an unattended pipeline can import, record, resolve and publish reliably. You'll know within a couple of weeks, with no money at risk.
- **A growing record of real questions** with timestamped market prices and real outcomes: a baseline of how good the crowd is, and a log of how questions were selected.
- **A cheap switch.** Turning on AI later is one settings edit and one free key, about 10 minutes, with a built-in $0 safety guard.
- **A decision point.** Once there's data, "should we invest?" becomes a look at real numbers instead of a guess.

**What it does not get you (honest limits):**
- **No AI results yet.** This setup tests the pipeline and the market baseline, not whether AI forecasts are any good.
- **AI evidence can't be back-filled.** An AI forecast only counts if it is made before the outcome is known. A future, smarter model may already have learned today's outcomes, so it couldn't fairly be tested on questions collected now. The AI clock starts the day AI is switched on. You can wait on that for as long as you like; the only cost is time.
- **Manifold is play-money**, and market creators resolve their own questions, so it is a convenient testing ground, not the final source. Its commercial terms need checking before any paid product.

Everything else (a polished app, paid AI models, an expert marketplace, industry versions) only matters if AI forecasts can add value, and that's a question data answers better than planning does. `FUTURE_BUILD_BRIEF.md` captures the plan for when constraints are lower.

## Changing settings (no coding)
Open `config.json` in your repository, click the pencil icon, edit, **Commit changes**.
- `daily_import_limit`: new questions per day. Start at 5; 10 is fine later.
- `mode`: leave as `collect_only`. (Other modes exist but are blocked from spending unless you deliberately change several settings.)

## Optional, later: the free AI experiment
Don't do this now. When you're ready, ask me and I'll walk you through it. It needs a free Gemini key created without linking billing, one secret, and one edit to `config.json`.
