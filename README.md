# project-site

The website for every project, in one place: **https://djp7.pythonanywhere.com**

| Address | What's there |
| --- | --- |
| `/` | the front page: everything in three kinds, **AI** (Hyperion), **OS** (DiceOS) and **CLI apps** (the Terminal apps). "Made by Dhruv" goes to `/me` |
| `/hyperion` | [Hyperion](https://github.com/dpatel7-dev/hyperion), the AI chip: a die you can explore, how it learns, what's different, and what's next. `/ai` goes here too |
| `/hyperion/lab` | the Hyperion Lab, a terminal app for the chip on DiceOS's paper: every file of the chip and its board (hyperion and hyperion-hardware, from GitHub), an editor, and a terminal (`help`, `test tpu`, `board`, `ping`, `grep`, `diff`, `compare`, `save`...) that shows GitHub's tests live as they run, and which step GitHub is on. GitHub, Tests, Report (copy it for Claude), Board (the real build and the virtual board) and Waves panels. A run whose report never arrives is closed with the reason. A change that passes can be saved to GitHub as a pull request. Running needs a one-time setup (below) |
| `/hyperion/lab/api/...` | what the Lab page and GitHub talk to: `status`, `run` (POST, needs the Lab key), `job/ID`, `job/ID?since=N` (the run's terminal lines), `job/ID/input`, `job/ID/log` (POST, the runner's lines, with that run's log key), `job/ID/report` (POST, signed by GitHub) and `job/ID/save` (POST, needs the Lab key: a passing change becomes a pull request) |
| `/dice/try` | the Dice Emulator: DiceOS with your settings on a pretend Pi or PC, in the browser |
| `/me` | Dhruv's own page: what he's made, the animals, and his GitHub |
| `/apps` | every Terminal app, and the one command that installs them all |
| `/dice` | [Dice](https://github.com/dpatel7-dev/DiceOS): set it up first, then put it on a Raspberry Pi (microSD card or NVMe drive) or a PC (USB stick) |
| `/diceweb/` | [DiceWeb](https://github.com/dpatel7-dev/DiceWeb), the same desktop, in your browser |
| `/dice/install.sh`, `/dice/dice.tar.gz` | Dice's installer, and Dice itself (with DiceWeb inside) for the installer and the updater |
| `/dice/setup` | where the DiceOS page saves a setup code (never a password); `/dice/setup/CODE.json` gets it back, for 30 days |
| `/dice/cloud/ID` | Dice Cloud's locked boxes (GET, PUT, DELETE). DiceOS and DiceWeb lock everything with the person's code before sending it, so this only ever keeps `{v, iv, ct}` it can't read. GET gives an ETag (and a tiny 304 when nothing changed); PUT with If-Match is turned back (412) if another computer saved first. Boxes nobody opens for a year are tidied away |
| `/dice/cloud/ID/history` | The last 5 versions of a box (at most one every 10 minutes), and `/history/N` for one of them |
| `/dice/ical?url=` | Axiom's calendar subscriptions on the website (GET): fetches a webcal:// or https:// link and passes it on only if it's an iCalendar (6 MB at most, 60 an hour for each visitor, never an address on a private network, and only for DiceWeb on this site) |
| `/dice/cloud/pair/ID` | A tiny locked box for adding a computer with a short code; gone after 10 minutes |
| `/dice/cloud/ID/files` | Dice Cloud files: how much room is used, and `/files/PART` for one part (GET, PUT, DELETE). Each file is cut into 4 MB parts, each locked on the computer with the file's own key, so this only keeps scrambled parts. 100 MB for each Dice Cloud and 300 MB for all of them together, unless `DICE_CLOUD_QUOTA_MB` or `DICE_CLOUD_TOTAL_MB` say otherwise |
| `/dice/cloud/ID/share/PART` | Lets a link open one part for a few days (PUT), or stops it (DELETE); `/dice/shared/PART` hands it out, and `/dice/get` is the page that unlocks it with the key in the link (after the #, which browsers never send) |
| `/dice/cloud/NEW/files-from/OLD` | After a new Dice Cloud code, the files move to the new box (POST) |
| `/gossip` | [gossip](https://github.com/dpatel7-dev/gossip)'s page. Its chat hub keeps `/api`, `/install.sh`, `/install.ps1` and `/healthz`, so every gossip already installed keeps working |
| `/tot` | [Tree of Thought](https://github.com/dpatel7-dev/Tree-Of-Thought), plus `/tot/install.sh` and `/tot/install.ps1` |
| `/pigeon` | [pigeon](https://github.com/dpatel7-dev/pigeon)'s web app (open it on your phone), its file server and installers |
| `/tidy` | [tidy](https://github.com/dpatel7-dev/tidy), the AI that tidies folders, plus `/tidy/install.sh` and `/tidy/install.ps1` |
| `/den` | [den](https://github.com/dpatel7-dev/Den), the beginner-friendly code editor, plus `/den/install.sh` and `/den/install.ps1` |
| `/pca` | [Project CLI Access](https://github.com/dpatel7-dev/Project-CLI-Access), plus `/pca/install.sh` and `/pca/install.ps1` |
| `/versions.json` | the newest version of each project: pca checks it to keep everything up to date |

A dock along the bottom of every page links them together: each app's mascot
with its name under it, plus Home, All apps, Dice, Start here and What's new.
The front door and the Dice page have no dock: they're the way in. **All
apps** opens a sheet of every app that you can search by typing what you want
to do ("music", "passwords"). On this site's own pages you can just start
typing, and on the apps page the typing goes into the Terminal in the sky.
Day or night follows the time of day: night from sunset, day from sunrise
(the front page's world changes with it, and so do the mascots out in it). Or
pick **Day** or **Night** at the bottom of All apps.

## The "checking you're a person" screen

The first time someone opens a page in a browser, they see a short loading
screen (about a second): a black background with the section's mascot doing
something, while their browser solves a small puzzle. When it's solved, the
page they asked for opens, and they won't see the screen again for 30 days.

- Nobody signs in, and nothing is saved about them except one small cookie
  that says "passed".
- Installers (`curl ... | sh`), `/versions.json`, the chat hub and pigeon's
  apps never see it, so pca, gossip and pigeon keep working exactly as before.
- The secret that signs the cookie is made by itself in `~/site-data/check-secret`.
- To turn it off, put these two lines in the WSGI file just above
  `from site_app import application`, then Reload:

  ```python
  import os
  os.environ['SITE_CHECK'] = 'off'
  ```

It stops simple bots that scrape pages. It doesn't change what a school or
office web filter thinks of the site.

## Your data is not in this folder

gossip keeps its accounts and messages in `~/gossip-data`, and pigeon keeps its
locked files in `~/pigeon-data`. Both live **next to** this folder, not inside it,
so you can delete this folder (or the whole web app) and set it up again
without losing anything. Don't delete those two folders unless you mean to.

Settings go in those folders too:

- `~/gossip-data/config.json`: gossip's name, signups and TURN servers for calls (see gossip's docs/HOSTING.md)
- `~/pigeon-data/config.json`: for example `{"quota_mb": 300, "signups": "first"}`.
  With `"first"` (the default), the first nest made on the site is its owner, and only
  people the owner invites (`pigeon invite`, or Invite someone in the browser) can make more.

## Put it on PythonAnywhere (step by step)

You need a free PythonAnywhere account. Free accounts get one website, which is
why everything lives on this one.

**1. Remove the old website (only if you have one).**
Open the **Web** tab. Scroll to the bottom and click **Delete djp7.pythonanywhere.com**.
This only removes the website setting. Your files, including `gossip-data`, stay.

**2. Get this code.** Open the **Consoles** tab, start a **Bash** console, and paste:

```sh
cd ~
git clone https://github.com/dpatel7-dev/project-site.git
```

**3. Make the website.** Back on the **Web** tab:

1. Click **Add a new web app**, then **Next**.
2. Choose **Manual configuration** (not Flask, not Django).
3. Choose the newest **Python 3** version on the list, then **Next**.

**4. Point it at this code.** On the Web tab, find **Code**, and click the link
next to **WSGI configuration file**. Delete everything in that file, paste in
everything from [`pythonanywhere_wsgi.py`](pythonanywhere_wsgi.py), and click **Save**.

**5. Start it.** Back on the Web tab, click the big green **Reload** button.
Open https://djp7.pythonanywhere.com and you should see the three mascots.

**Free accounts expire after a month without a visit to the Web tab.**
Once a month, open the Web tab and click **Run until 1 month from today**.

## The Hyperion Lab (set it up once)

The Lab page sends your code to GitHub, GitHub runs Hyperion's tests on its
own computers (the `Lab` workflow in the hyperion repo), and sends the report
back here, signed so nobody else can fake one. Three things need to match: a
**GitHub token** (so this site can start the workflow), a **Lab secret** (so
GitHub can sign the report) and a **Lab key** (the password you type on the
Lab page, so strangers can't use up your GitHub minutes).

1. **Make the token.** On GitHub: your picture (top right) > **Settings** >
   **Developer settings** > **Personal access tokens** > **Fine-grained tokens**
   > **Generate new token**. Name it `hyperion-lab`, pick **Only select
   repositories** > `dpatel7-dev/hyperion` and `dpatel7-dev/hyperion-hardware`,
   then under **Repository permissions** set **Actions**, **Contents** and
   **Pull requests** to **Read and write**. Nothing else. (Actions starts the tests; Contents and
   Pull requests let **Save to GitHub** turn a passing change into a pull
   request.) Press **Generate token** and copy it (it starts with
   `github_pat_`).
2. **Set up the Lab here.** In a PythonAnywhere Bash console:

   ```sh
   cd ~/project-site && python3 site_hyperion.py setup
   ```

   Paste the token when it asks (you won't see it as you paste: that's on
   purpose) and press Enter. Then just press Enter for the next two questions:
   it makes a new Lab secret and a Lab key for you. It prints the **Lab
   secret** and the **Lab key**. Keep this console open.
3. **Give GitHub the secret.** In the hyperion repo on GitHub: **Settings** >
   **Secrets and variables** > **Actions** > **New repository secret**. Name:
   `HYPERION_LAB_SECRET`. Secret: the Lab secret from step 2. **Add secret**.
4. **Check it.** `python3 site_hyperion.py check` says whether this site can
   reach GitHub and start the workflow. Then reload the site (the `touch` line
   below), open `/hyperion/lab`, sign in with the Lab key and type `ping` in
   its terminal. In about a minute it says whether GitHub has the same Lab
   secret as this site. Then `test` runs the tests (3 to 6 minutes).

**A run that never comes back** (it says "running" and nothing happens, or "The
report never arrived"): `HYPERION_LAB_SECRET` on GitHub isn't this site's Lab
secret. `python3 site_hyperion.py show` prints it (and its id, which the Lab and
GitHub's run show too). Paste it into the secret on GitHub (hyperion > Settings >
Secrets and variables > Actions > `HYPERION_LAB_SECRET` > the pencil > Update
secret), then type `ping` in the Lab.

Made the token before Save to GitHub existed, or before hyperion-hardware? Edit
it on GitHub (Fine-grained tokens > hyperion-lab > **Edit**): add
`dpatel7-dev/hyperion-hardware` to its repositories, set Contents and Pull
requests to Read and write, and press **Update**. Nothing changes here. (Only
the hyperion repo needs the secret: the board check is part of its Lab run.)

All of it is kept in `~/site-data/hyperion-lab.json` (only you can read it),
never in this folder or on GitHub. `python3 site_hyperion.py show` prints the
Lab key again if you forget it. Running `setup` again (say, for a new token)
keeps the key and the secret unless you type new ones. If you also run the
backup website, set the Lab up there too, in its own folder, and when it asks
for a secret paste this site's Lab secret, because GitHub keeps just one.

## Hyperion's models, live (set it up once)

`/hyperion/try` lets anyone try Hermes, Orion and Kepler (Phaethon is too big
for this server). Until this is done, the page still opens and says the models
aren't here yet. In a Bash console:

```
pip3 install --user numpy
cd ~/project-site && python3 site_models.py setup
```

It gets the models' code from GitHub (into `~/site-data/models/code`), then asks
for a Hugging Face **Read** token (huggingface.co/settings/tokens) and
downloads the trained files from your private `dpateldev7/hyperion-models`
(into `~/site-data/models/trained`). It uses the token once and doesn't keep
it. If PythonAnywhere won't let a file download, it says which, and where to
upload it by hand on the **Files** page. Then reload the site.
`python3 site_models.py show` says what's there. Run `setup` again after a new
training run. Each visitor can try 40 times an hour (600 an hour for everyone).

The Forge's worker gets the same models with
`python3 tools/forge_worker.py --fetch` (on the computer that trains).

## Helios: free keys and the app in the browser (set it up once)

Anyone can open **/helios/app**, press **Sign in with GitHub**, and use the Nyx
models right there, or press **Make a key** for the Helios app on their own computer
(`helios login`). **/helios/key** goes straight there. No email and no phone: GitHub
does the signing in (and lets people make a GitHub account on the way), and the
website only learns their public GitHub name. Each account gets 100 requests a day,
everyone together 3,000, and once the month's estimated RunPod spending reaches $30
it waits for the 1st (you choose all three). Keys are shown once and kept as hashes.
How it all works is at the top of `site_helios.py`.

1. **The Nyx endpoints on RunPod first** (hyperion-model-training's
   `serve/README.md`), and their endpoint IDs: phaethon-nyx, phaethon-code-nyx and
   hyperion.
2. In a PythonAnywhere **Bash** console:

   ```
   cd ~/project-site && git pull && python3 site_helios.py setup
   ```

   Paste a RunPod key (or use Aegis's), the three endpoint IDs, and the limits
   (press Enter for the ones in brackets).
3. **Sign in with GitHub**, once:

   ```
   python3 site_helios.py github
   ```

   It shows the website's two addresses to put into a new GitHub OAuth app
   (github.com/settings/applications/new), then asks for its Client ID and a
   client secret, and checks them with GitHub. Then **Web** tab > **Reload**.
4. `python3 site_helios.py check` says whether the endpoints and GitHub answer;
   `python3 site_helios.py show` says how much was used today and this month;
   `python3 site_helios.py people` lists the accounts; `off`, `on` and `limit`
   change one (by its GitHub @name or the start of its key).

The app's files are in `apps/helios/app/`: the same files as Helios's own `app/`
folder (copy them across when Helios changes).

## Aegis: the hidden line (set it up once)

Aegis is never linked from the site, and every `/aegis/...` address answers
"not here" unless you're meant to be there. You sign in to its admin page with
a password **and** a passkey (your fingerprint, face, PIN or a security key);
the people you let in get a key that works with Helios and their own programs.
How it all works is at the top of `site_aegis.py`.

1. **Make the endpoints on RunPod first** (the Aegis guide in
   hyperion-model-training says how), and copy their three endpoint IDs.
2. **Make a RunPod key just for this website.** runpod.io > **Settings** >
   **API Keys** > **Create API Key** > **Restricted**, allowed only on your three
   Aegis endpoints. Copy it.
3. In a PythonAnywhere **Bash** console:

   ```
   cd ~/project-site && git pull && python3 site_aegis.py setup
   ```

   Press Enter to keep the website's address, paste the RunPod key (nothing
   shows while you paste, which is normal), then the three endpoint IDs.
4. It prints a **one-time link** (it works once, for 30 minutes) and your
   **admin page** address. Reload the website (**Web** tab > **Reload**), then
   open the one-time link on your own computer or phone. Choose a password (12
   or more characters; a few words together is good) and make the passkey when
   your device asks.
5. **Bookmark the admin page.** Nothing links to it. Sign in there with your
   password, then your passkey. From it you give people access (a claim link is
   best: they see their key, you never do), turn them off, wake the models, and
   approve new versions the models made of themselves.
6. `python3 site_aegis.py check` says whether this website can reach RunPod.
   **A free PythonAnywhere account can:** it only reaches sites on its
   allowlist, and `api.runpod.ai` is on it. (A free website has few workers,
   so Aegis never keeps one waiting for Kimi K3: after a few seconds it hands
   back a job to check, and Helios checks it by itself.)

Lost your passkey? `python3 site_aegis.py reset` ends every session, makes the
admin page a new address and prints a new one-time link (members keep their
keys). `python3 site_aegis.py lock` signs out every admin session at once.
Everything is kept in `~/site-data/aegis/` (only you can read it), never in
this folder or on GitHub.

## Update it

When any project changes, its copy here gets refreshed. To put the newest
version online, in a Bash console:

```sh
cd ~/project-site && git pull && touch /var/www/djp7_pythonanywhere_com_wsgi.py
```

The `touch` part does the same as the green **Reload** button on the Web tab:
PythonAnywhere keeps running the old program until the website is reloaded,
even after `git pull` has changed the files. (The site also notices by itself:
the first visit after a pull shows "This website was just updated and is
restarting" and reloads it. If that note stays for more than a minute, click
**Reload** on the Web tab.)

To check it worked, open `/versions.json` on the site: it should list the same
versions as the apps' GitHub pages. If `git pull` stops with *"Your local
changes would be overwritten"*, the copy on PythonAnywhere was changed by hand.
Throw those changes away and take GitHub's version (gossip's and pigeon's data
live outside this folder, so nothing of yours is lost):

```sh
cd ~/project-site && git fetch && git reset --hard origin/main && touch /var/www/djp7_pythonanywhere_com_wsgi.py
```

## Start over

Delete the web app on the Web tab, then in a Bash console:

```sh
rm -rf ~/project-site
```

and follow the steps from step 2. `~/gossip-data` and `~/pigeon-data` are untouched.

## Try it on your own computer

```sh
python3 site_app.py --port 8080 --data ./test-data
```

Then open http://localhost:8080. (`--data` keeps the test accounts and files in
`./test-data` instead of your home folder.)

```sh
python3 -m unittest discover tests
```

## For whoever changes the projects

`apps/` holds copies of the parts of each project the site serves: gossip's
hub, page and installers; pigeon's server, web app and installers; and the
Tree of Thought, tidy, den and pca installers. `pages/art.js` holds the mascots' pixel art.
`site_shell.py` and `pages/shell/` are the parts every page shares: the dock,
the All apps sheet, day and night, and the shared look of the site's own pages.
With the projects cloned next to this folder, refresh all of it with:

```sh
python3 tools/sync.py
```

Python 3 standard library only. No packages to install.
