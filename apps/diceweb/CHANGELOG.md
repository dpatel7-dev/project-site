# Changelog

## 2.14.0

- **Gateway: everything of yours, from here.** A new app, and what Dice Workstation opens with.
  - **Your Dice**: your other Dice computers from Dice Cloud, and whether they're on. With DiceLink on a Workstation, **Turn on** and **Use it** for your Dice PC at home (its own screen opens in DiceLink's window).
  - **Continue**: what's due this week in Axiom (late in red), and the notes you last wrote, from any of your computers.
  - **Dice Drop**: send a link or some text to one computer or all of them, and open, copy or clear what came here.
  - **Cloud PC**: whether yours is on, its graphics card, and its desktop in a click.
  - **Your web apps**: the sites you use as apps, with Google Classroom, Drive, Canvas and the like to add in one go, and cloud games (Xbox Cloud Gaming, GeForce NOW, Boosteroid, Amazon Luna).
  - Not on Dice Cloud yet? **Bring your Dice here**: type your Dice Cloud code, or use a short code from a computer that has it.
- **Dice Workstation: Leave nothing here.** On a Mac other people use, quit with Leave nothing here (in the Gateway, or when you quit): Dice saves everything to Dice Cloud, says goodbye to it, clears what the browser kept for Dice and Dice's own settings, and quits. If Dice Cloud can't be reached, it asks first.
- Dice Workstation's dock starts with the Gateway and Axiom; it calls itself "Dice Workstation on (the Mac's name)" in Dice Cloud.

## 2.13.0

- **The planner, on its own (`?planner=1`, and the website's /planner).** Axiom with nothing else of DiceWeb around it, for anyone with a browser: a school Mac, a Chromebook or a phone. Classes, homework, tests, the calendar, notes, study sessions and reminders, the same as in DiceOS. It installs as an app where the browser allows it ("Install as an app", or Add to Home Screen on an iPhone), works with no internet once it has opened, and **Sync** turns on Dice Cloud, so it's the same on your Dice PC, DiceWeb, Dice Workstation and your phone.
- **Dice Workstation** (DiceOS's desktop as an app, on a Mac or Linux): DiceWeb knows when it's one. It's called Dice Workstation; Restart and Shut down become **Restart Dice** and **Quit Dice** (the computer itself is left alone); Settings leaves out Wi-Fi, Bluetooth, the screen, Shield, the password and the computer's name, time zone and keyboard, which are the computer's own; the Store's apps come from the computer (the App Store, or a school's Self Service); games and websites open in the computer's own browser. After an update, Dice restarts itself onto the new one.

## 2.12.3

- **Settings, Power and updates: "Something not working? Make a report."** It gathers what DiceOS sees (its version, the screen, the graphics chip, whether apps are in windows, and the page's own recent errors) as text to copy or save in Downloads, for whoever is helping you. No passwords, keys, network names or addresses go in it.
- **The Store: Get set up.** "For work and school" (LibreOffice and Visual Studio Code) and "For Minecraft" (Prism Launcher, with what to pick on a Raspberry Pi 5), each in one go.
- **While an app of its own is open (Lens, Minecraft, a game), the world behind the desktop keeps still,** so the graphics chip is all theirs.
- Fixed: the on-screen keyboard stayed on the screen after the app it was typing into had closed, and pushed every app on DiceTV up off the top of the screen.
- Fixed: Dice Cloud's clouds were hard grey blobs over its title at night. They're soft now, and off to the side.

## 2.12.2

- **Dice Cloud PC: Set one up for games, step by step.** A tutorial for Google Cloud, Amazon Web Services or DigitalOcean: signing in, asking for a graphics card, keeping its address, letting the games through, making the computer, running DiceOS's setup (with a Copy button), the restart for the driver, adding it here, playing, and switching it off. Each step has a button to the right page; the steps down the side tick off as you go, and it remembers where you were (asking for a graphics card can take a day). DiceGaming opens it too.
- **When apps aren't opening in windows, DiceOS says why as it starts,** with the button that fixes it (Get it, Restart the desktop, or Try again), instead of leaving it in Settings, Screen.
- The desktop's own password box (Wi-Fi's) no longer gets Chromium offering to save the password: the desktop is drawn by a web engine, and that was the engine's offer showing through.

## 2.12.1

- **Dice Cloud PC: where to rent one for games.** Four companies with graphics cards that can stream games, with what to pick, the price by the hour (December 2026), the region nearest the US East Coast, and the one thing each asks first: Google Cloud (L4), Amazon Web Services (T4), DigitalOcean (RTX 4000 Ada) and TensorDock (RTX A-series, the cheapest). It also says which cards can't stream at all (A100, H100, H200: no video encoder).
- **DiceGaming pairs with your Dice Cloud PC by itself.** Its Dice Cloud server hands Sunshine the PIN, so there's nothing to type, and Sunshine's own page never has to be open to the internet.
- Dice Cloud PC shows which graphics card a Cloud PC has, and its steps say which ports games need and what to do after the driver arrives.

## 2.12.0

- **Smooth moves the world on a Raspberry Pi.** It used to wait for 50 frames a second before letting the world behind the desktop move, so a Pi at 45 kept a still picture. Now 38 is enough, and on a computer that's only just keeping up the world moves 20 times a second (30 with plenty to spare), so everything else keeps its speed.
- **Full glass can't freeze the screen any more.** Choosing it is a try: if the screen stops, or crawls under 10 frames a second, in the first 20 seconds (or DiceOS starts again in the middle of it), it goes back to Smooth by itself and says why.
- **Settings, Screen says whether apps are really opening in windows,** and if not, why: labwc (what gives apps their windows) isn't installed, is too old, stopped when it started, or is ready and only needs the desktop to restart. A button does whatever's next: Get it, Restart desktop, or Try again.
- **DiceGaming: Shadow PC and Boosteroid.** Shadow PC is a whole Windows PC in the cloud, so it's the one for Minecraft: Java Edition with your mods (the others don't have it). A new Minecraft card says what plays where, and opens or gets Prism Launcher.

## 2.11.1

- **Settings, Performance says who's really drawing,** the graphics chip or the processor, for the screen and for the desktop, and why (the drivers missing, the desktop started without the chip after trouble, or the switch below). It also shows which DiceOS this is.
- When the graphics drivers arrive during an update, the "Restart now?" question comes once the desktop is back, even if it reloaded right then.
- DiceLink: this screen tells you when a laptop's line didn't open.

## 2.11.0

- **Settings, Screen, "Apps open": In windows or Full screen.** In windows (the new way on DiceOS), Lens, Store apps and games each get a window with a title bar over the Dice desktop; Alt + Tab goes between them. Full screen is one thing at a time, which suits a TV and a remote.
- DiceLink: a laptop that's controlling this screen from beside it, or seeing it through an HDMI capture adapter, gets no picture over the line until it asks again (much less data), and the laptop is told how big this screen is.

## 2.10.1

- **Smooth, for real.** With Smooth on, the world behind the desktop now stays still unless the computer has frames to spare. Then it moves at 30 frames a second. A picture moving 7 times a second looked broken; a still one looks calm, and typing gets the computer's whole attention. Without Smooth, the world moves at 30 frames a second (it was 20).
- **Settings, Performance shows whether the graphics chip is drawing.** On DiceOS it says why when it isn't, and offers to get the drivers. When DiceOS has got them, it asks to restart so they're put to work.

## 2.10.0

- **SereneTab is now Lens, and on DiceOS it's a real browser.** SereneTab showed websites inside the desktop, which lots of sites refuse, so signing in, films and music were sent to a full-screen window with no way out but a key you had to know. On DiceOS, Lens is now Chromium itself, on top of Dice, in Dice's colours: every site works, signing in and videos too, and Dice's start page is in every new tab. To come back to Dice, close the last tab, press Back to Dice (on Lens's bar, or at the bottom of the start page), or hold Esc. Your tabs are there next time.
- Links from Deuce, Dice Cloud and other apps open in Lens too. A question for Deuce opens as a search.
- Lens's mark: a round glass lens with the spectrum around its rim.
- On the website and in the emulator, Lens is still the browser inside the page, with its tabs down the side.
- Fixed: pressing Esc on the start page showed Dice's home screen inside the tab.

## 2.9.4

- **Check now never looks stuck.** On DiceOS, Settings, Power and updates shows what the updater is doing from the first second ("Looking for a newer DiceOS…"), and how long it's been going until it's finished.
- The Terminal on DiceOS says when it couldn't reach DiceOS's helper at all, instead of "The shell has closed".

## 2.9.3

- **The desktop always comes up.** On DiceOS it now tells the computer it's up, and that it has drawn something, every 20 seconds. If it never does after starting (a black screen with only the pointer on it), DiceOS starts it again by itself, and after two tries it starts it without the graphics chip and says so in a note.
- DiceOS's helper is called **Prism** now (it was diced): in This Dice, and everywhere it's mentioned.

## 2.9.2

- **This Dice has everything inside it now, not gears.** Open it up and there are the things themselves: the computer at the bottom (a little circuit board), diced up the middle as a column, and round it Linux (an engine with cooling fins), the screen (with the desktop on it), DiceWeb's windows, Shield, Deuce in its two rings, DiceLink's laptop sending its signal and Dice Cloud, each wired to diced with light running along the cable. Open it further and they rise right up out of the box into a tower, and the lid lies back out of the way.
- Fixed: the two sides that swing out had a smudge under them, from a floor inside each side that isn't really there.

## 2.9.1

- **This Dice opens like a cabinet now**, instead of its sides falling off: the lid lifts and two sides swing out on hinges, and inside is a machine, nine geared plates turning on a shaft (one for each part of this Dice, from the computer up), with brass gear trains, pillars and chips with lights on. The same die as on the DiceOS page, drawn sharper (as many dots as the screen has).

## 2.9.0

- **Smooth.** Blurring what's behind every glass panel, again on every frame, was most of what a Raspberry Pi spent its time on (about 7 frames a second, and typing that lagged behind). Smooth keeps the glass's colour and its rim of light without the live blur, and the world behind moves gently and stands still while you type. It's on by itself on DiceOS on a Raspberry Pi, and on anything whose screen falls behind; Settings, Performance, Glass changes it. In our tests on a slowed-down computer: 30 frames a second became 60, and a key took 29 ms to show instead of 76.
- **Sizes.** Settings, Desktop, Sizes makes the bar on top, the dock and the widgets each bigger or smaller (70% to 200%). 100% is the size they were made at, and it still fits itself to the screen. Right-click the desktop for "Sizes of the bar, dock and widgets…".
- **SereneTab shows nearly every site in its own tabs on DiceOS.** Shield takes off the headers that kept big sites (Google, GitHub, Reddit…) out of other pages, in the desktop's own tab only, so they open in a tab straight away instead of starting a slow second browser. Signing in, and films and music, still get a window of their own, and now it comes from the desktop itself: it's there at once, and Super + Esc (or Home on the remote) closes it.
- **DiceLink's doorbell works.** Ringing a PC that's "off" like a TV used to do nothing: the laptop saw that it was still saying hello and called it "already on". Now the PC says it's asleep, the laptop rings, and the PC wakes up, goes ding-dong and says so. DiceOS's helper listens for the doorbell too, so Chromium slowing the page down while the screen is off doesn't matter, and a Raspberry Pi left on at home wakes a PC that's really off even with its screen off. DiceLink has a Try it button for the doorbell.
- **This Dice**, in Settings, About: the die in 3D. Turn it with the pointer, and open it up to see everything this Dice is made of, as it is right now, from the computer up to Dice Cloud.
- On DiceOS: Settings, Performance can turn off drawing with the graphics chip (if a screen ever draws wrong with it), and Settings, Screen has Full resolution on a 4K TV (a Raspberry Pi draws at 1080p otherwise).
- The Store says what went wrong when an app stops straight away, instead of "Opening…" and then nothing.

## 2.8.2

- Fixed: on DiceOS, the screen reloaded every few seconds and never settled. DiceWeb was comparing DiceOS's version number with its own to spot an update, and when the two numbers differed it reloaded again and again. Now it reloads only when DiceOS really changes underneath it.

## 2.8.0

- **DiceLink: your Dice PC, from anywhere in the world.** Turn it on in the new DiceLink app and it shows a pairing code. On your laptop (Mac, Windows or Linux) install the dicelink terminal app with one line, like the other terminal apps, and pair it. From then on, `dicelink` opens this PC in a window of its own: a sharp, smooth picture with sound, your keyboard and mouse (Mac's ⌘ works as Ctrl), Sharp, Smooth or Saver, full screen, and the keys a laptop can't send (Ctrl+Alt+Del and friends) from a menu. Everything that goes through the website is sealed with the pairing code, so only your PC and your laptop can read it; the picture goes straight between the two. A Dice PC in standby wakes up when you connect, and one that's really off is woken by another Dice device left on at home (Wake-on-LAN). Ask me first, keyboard and mouse on or off, and a list of who's connected with Disconnect.
- **Inputs is an app of its own**: the KVM switch (the TV's other HDMI inputs, a PC screen's other inputs, Deskflow for the keyboard and mouse) has its own window, icon and place in the Dice menu and Search.
- **The Terminal apps are the real ones now.** hum is exactly hum: its own panel, garden, Bumble and small player. magpie's picker and window, den's editor (run, preview, terminal, Ember), tidy and hey are their own pages and their own code, so they look and work just like on a Mac. gossip looks the way it does in a terminal: Arctic or Daylight, Pebble, PEOPLE and SERVERS, the menu on Tab, and /commands.
- **A much more capable Terminal.** Each command and its output is a block you can fold, copy or run again, with how long it took. Commands are coloured as you type (red when there's no such command). A command palette (Ctrl+Shift+P), panes you drag to any size, zoom one pane, type into every pane at once, rename tabs, and Ctrl+click on a file, folder or web address. `edit notes.txt` opens a small editor right in the pane. The shell learns $VARIABLES, export, alias, ||, ~, * and ? in names, ls -l and -a, seq, type and more, and tidy, hey and the other suite apps run in a pane.
- On DiceTV, hum's panel works with a controller or remote: the arrows move between its buttons, A presses one and B closes it.
- Fixed: switches were hard to see in dark mode (a dark knob on a dark track).

## 2.7.0

- **Axiom's calendar, rebuilt.** Day, Week, Month and a List, with your own events that repeat (every Tuesday, every other week, the second Thursday of the month, until a date), reminders, places and notes. Drag an event to move it, or its bottom edge to make it longer. Type it the way you'd say it: "Soccer every Tuesday at 5pm", "Dentist Friday 3pm for an hour at Main St Clinic", "Trip Dec 20 to Dec 27", and it shows you what it understood before you press Enter. More than one calendar, each with its own colour, and your classes and what's due are on it too.
- **Calendars from anywhere.** Bring in an .ics file (from Google Calendar, Outlook, Apple Calendar or your school), or subscribe to a webcal:// or https:// link so it keeps itself up to date (every 6 hours, or Update now). Time zones, repeats, skipped and moved days, and cancelled events all come through. Any calendar saves back out as an .ics file. On DiceOS, Dice fetches the link for you; on the website it goes through the site, which only passes calendars on.
- **Notes, rebuilt.** Notebooks (folders), checklists you tick in the reading view, headings, bold, links, tables, quotes and code, all written as Markdown so the files work anywhere. Write, Read, or both side by side. Link one note to another with [[its name]] (the other note shows what links to it), tag things with #words, pin the ones you need, and search inside every note. A toolbar for the formatting, or Ctrl+B, Ctrl+I, Ctrl+K and Ctrl+Shift+C; Enter carries a list on. Axiom's class notes move into a School notebook, a folder for each class.
- **One search for everything.** Ctrl+Space (or the magnifier in the menu bar, the dock, DiceTV's top bar, or Y on a controller) searches apps, open windows, settings (with Show me how), your notes by what's in them, your calendar and tasks, your files, SereneTab's Later and history, and what you copied. It answers right there too: sums, conversions, timers, "dentist friday 3pm" onto the calendar, "todo essay due monday" into Axiom, ":heart" for emoji. The best match comes first, with a preview beside it; Tab narrows it to one kind. The Dice menu shows the same results as you type.
- **Terminal, with tabs and panes.** Tabs (Ctrl+Shift+T), panes side by side or one above the other (Ctrl+Shift+D and Ctrl+Shift+E), Alt + the arrows between them. Tab shows a list of what fits when there's more than one; a grey suggestion from what you typed before (→ takes it); Ctrl+R searches everything you've typed; Ctrl+Shift+F finds in what's shown. Seven colour themes and bigger or smaller text from the ⋯ menu. In a browser its own shell does a lot more now: pipes (cat list.txt | sort | uniq), a && b, a ; b, > and >> after any command, and cp, mv, grep, find, head, tail, wc, sort, uniq, tree, calc, cal and man. On DiceOS every pane is a real shell.
- **Deuce on the web.** Without DiceOS's brain, Deuce now still answers hello, how are you, thanks and jokes, opens any app by its name (SereneTab, hum, gossip…), flips a coin, rolls dice, picks a number, reads your calendar ("what's on my calendar this week?"), adds to it ("add dentist friday at 3pm to my calendar"), keeps lists in Notes ("add milk to my shopping list", "what's on my shopping list?") and looks words up ("define ephemeral"). It no longer answers a hello with a Wikipedia page.
- **Smoother.** Saving happens when the computer has a moment to spare, and straight away when you leave, so typing never waits for it. Windows glide when you drag them. The world behind slows down while you type or drag, and rests behind a window that fills the screen. Long lists of notes and long Terminal output only draw what's on screen.

## 2.6.0

- **It fits the screen.** The bar along the top and the dock size themselves to the screen: smaller on a laptop, a TV at 720p or a Pi's touch screen, a little bigger on a big monitor. The widgets shrink with them and never pile on top of each other.
- **Widescreen monitors.** On an ultrawide (21:9 or 32:9), DiceTV keeps everything in the middle with your world filling the sides, and on the desktop, dragging a window to an edge fills a third of the screen (Super + the arrow keys steps through them).
- **The Dice menu.** Press the Windows key, or the die at the start of the dock: your pinned apps, everything else from A to Z, search as you type, and power. Right-click an app to pin it or keep it in the dock. On DiceTV the Windows key opens the TV's menu, which has the die on it now.
- **A cinematic start in Traced mode.** It starts like the usual DiceOS, only like a film: black bars, the die turning in the dark, the name and your greeting. Then the painting: a pen traces your world on paper, brushes paint it in, and the desktop comes up.
- **Shield's icon** in the top bar is a proper shield now: green with a tick when it's on, grey when it's off, with how many it kept out.
- **SereneTab, rebuilt to fit more.** Your tabs go down the side, so dozens fit (they fold down to little tiles on a small screen, or with Ctrl+\\). One slim bar holds back, forward, reload and the address bar, with Shield, zoom and Save for later inside it, and the page gets the rest. Right-click a tab to pin it, duplicate it, open it beside this one or close the others; Ctrl+Tab (or Ctrl+Shift+] and [) moves between tabs; typing in the address bar offers to switch to a tab that's already open. The new tab page fits more too: the weather with the next few hours, up to 24 shortcuts, Jump back in (tabs you closed and places you've been), Later (pages you saved with Ctrl+D), what's due today, and a note on warm paper.
- **hum** takes Music's place: Dice Radio, your own songs and YouTube links, with playlists, in a panel at the side, while a bumblebee flies along the bar and the garden dances. Ctrl+Alt+M plays and pauses.
- **The Terminal apps, built in.** tidy sorts your Downloads into folders by kind (with Undo), hey turns plain words into a command and explains each part and how risky it is, magpie keeps your clipboard's history (Ctrl+Alt+V), den is a little workshop for scripts (run one and see what each line did), and gossip is end-to-end encrypted chat with gossip on any computer, through gossip's own hub.
- **Make it yours goes further** (on the DiceOS page). Pick apps to install from Flathub, and websites as apps. Open a version of DiceOS in a new tab and arrange the dock, DiceTV's Home, the Dice menu and the widgets; its Store and Settings work too, and everything comes back to the page. And copy files and folders from your computer: they're packed into dice-files.zip right there (nothing is uploaded) and DiceOS copies them into your home folder when it first starts.
- Fixed: Deuce couldn't answer "what's the weather tomorrow?" (the forecast it got only had today in it).

## 2.5.0

Three things no other computer does:

- **Oops: undo for the whole computer.** Changed a setting, closed a window, moved a file to the Trash, removed a widget, deleted a reminder, started a mode, took down a note? It's all on one list, newest first, each with Undo. Super + Z takes back the last change on the desktop (Super + Shift + Z, or the die menu, shows the list); on the TV it's in Quick access, or say "Deuce, undo that" or "what did I change?". A window comes back where it was; a file goes back to its folder. The things you'd most want back show a bar with Undo for a few seconds. It's kept across restarts. On DiceOS it covers your real files too.
- **Lookouts: Deuce keeps watch and tells you.** "Tell me when the Knicks game starts" (with Watch it when it does), "let me know when it stops raining", "warn me if it drops below freezing", "tell me when this page changes" (it quotes what's new), "tell me when bestbuy.com says in stock" (Deuce's brain reads the page, so it doesn't have to be the exact words), "let me know when the price on this page drops below 50", "tell me when the internet is back". Up to 12 at once; they're in Deuce for PC's Reminders tab with a Stop button, and they end by themselves after a week. Pages need DiceOS (it reads them); games, the weather and the internet work everywhere.
- **Show me how: Deuce lights the way.** Ask "how do I change the wallpaper?" or "where's Bluetooth?" and, instead of directions, Dice opens the right place itself, dims everything else and puts a ring of light round the very switch you need, with a line on what it does. Press it (OK on the remote) and it goes on to the next step. 35 walk-throughs; Help, Show me how lists them all.

And more:

- Reminders for a moment, not a time: "remind me to stretch next time I open Netflix", "remind me to check email when I'm on the desktop", "…when I turn on the TV".
- Roll for it: can't decide? The die tumbles and picks something to watch, listen to or play, leaning toward what you haven't opened in a while. "What should I watch?", the die menu, Quick access, or the card at the end of DiceTV's Today.
- Float: any window, small and on top in a corner, see-through until you point at it, and it comes along to every desktop. The Window menu, the window's own menu, or "Deuce, float this window".
- Fridge notes: "Deuce, leave a note on the TV: pizza's in the fridge". It's a yellow note at the top of DiceTV's Today and under the big clock, for whoever's next. Press it when you've seen it (and Oops can put it back).

## 2.4.0

- Deuce has a brain: a language model that runs on the computer itself (nothing you say leaves it). On DiceOS, Settings, Deuce sets it up in one go and picks the model for the computer: Qwen 3.5 in five sizes, from Quick (2B) for small computers and Smart (4B) for a Raspberry Pi 5 with 8 GB, up to Smartest (35B) for a big PC. In Chrome 148 or newer, Deuce uses Chrome's built-in model instead.
- With it, Deuce understands whatever you say, however you put it, and keeps up with a conversation ("and tomorrow?"). It does things on the computer (anything Deuce could already do, now from any wording, and several at once), looks things up on the web and answers with its sources, reads the page or window in front of you ("what's this page about?"), writes things for you (an email, a message, a plan) with Copy and Save to Notes, and works out sums exactly. You see each step it takes.
- The quick, sure things ("volume 30", "open Netflix") still happen instantly, without the brain. Settings, Deuce can send everything to the brain, or nothing.
- Deuce knows more without the brain too: sums and conversions ("15% of 80", "5 miles in km", "70 F in C"), the time in other places ("what time is it in Tokyo"), how long until a day ("how many days until Christmas", "days until June 18"), a briefing for your day ("good morning"), and two things at once ("turn on dark mode and play some music").
- The desktop looks like DiceTV now, with a Mac's way of working: the menus and the clock in two glass pills along the top, DiceTV's big app tiles in the dock with a name when you point at one and die pips under what's open (two under the one you're in), glossy window buttons, and each window's app tile and name in its title bar, tinted with the app's colour.
- App icons draw their pictures bigger, like DiceTV's tiles.
- Fixed: Files on a brand-new computer couldn't list the Trash. Settings, Look's row of ambient-screen choices could push the page wider than the window.

## 2.3.0

- Traced mode (Settings, Look; it used to be Heavenly looks, and that setting carries over): every world is painted by hand, pixel by pixel. The sky comes in dithered bands with brush strokes and high wisps, the sun in stepped rings, the moon with the Milky Way behind it. The land is laid in with two sizes of brush, warm where the light hits and cool in the shade, and an ink line is traced round everything that stands in front of something else.
- Every world has its own painted details now: cottages, a barn and patchwork fields on the hills; a cabin, a waterfall and a dock with a rowboat in the mountains; a lighthouse, shells, a sandcastle and footprints on the beach; water towers, a billboard, shop awnings, a crossing and a traffic light in the city; mushrooms, ferns, logs and a dead tree in the forest; a railway with telegraph poles across the desert; an igloo and a fishing flag on the ice; a shipwreck, an anchor and a chest under the sea; beehives, a stone wall and wind turbines in the meadow; a willow and stepping stones by the pond.
- And little things happen if you watch: sheep grazing, smoke from chimneys, a hot-air balloon, flocks of birds, a plane with its trail, a train crossing the desert, a tumbleweed, vultures circling, a dolphin, gulls, a crab, a lighthouse beam at night, cars with their headlights, pigeons on the roofs, deer, a squirrel, rabbits hopping, an owl blinking at night, bats, butterflies, bees, a cat flicking its tail on the hedge, penguins, a seal looking up, a whale's tail, fish, jellyfish, a turtle, ducks with ducklings, a frog hopping between lily pads, a heron and dragonflies. No petals.
- Traced mode's own start-up: a pen traces your world across a sheet of paper, brushes paint it in, the die drops onto it and DiceOS's name appears on a paper label. Restarting and shutting down paint it back out to paper.
- Traced mode gives the rest of the system the same care: a fine paper grain in the glass, an ink line round panels, tiles and icons, lit top edges, and focus shown with a drawn line. Nothing glows.
- The desktop is more like a Mac: a menu bar along the top (the die menu, the app you're in, File, Edit, View, Window and Help, then Shield, Wi-Fi, sound, search, Deuce, Control Centre and the clock), round close, minimise and zoom buttons on the left of each window with its name in the middle, a roomier dock with a dot under what's open, and Home at the top right. Settings, Desktop can put the tray back at the bottom, or make the dock grow under the pointer.
- Nine more widgets: Calendar (with what's due marked), Reminders (type "at 6" or "tomorrow"), World clock, Timer, Countdown, Shield, Screen time, Modes and Ask Deuce.
- Shield, built in: blocks ads and trackers everywhere in SereneTab (and on DiceOS across the whole computer), cleans up YouTube's ads, counts what it kept out, and can be paused for a site.
- SereneTab is DiceOS's browser for every link: private tabs, pinned tabs, zoom, split view, Shield's count on the toolbar, and "Ask Deuce about this page".
- Deuce on a PC: a panel like Cortana (Super + C) with Today, Reminders and a Notebook; ask it anything and it reads the web and answers with its sources. It remembers what you tell it to, and nothing else.
- Modes (Focus, School, Play, Chill, Night and your own), Routines, Your week, and windows that come back where they were after a restart.
- Inputs, step by step: a guide for setting up the KVM switch on a TV, a PC screen, or a keyboard shared with Deskflow, with checks along the way.
- A restart and shut down screen of its own.

## 2.2.0

- Heavenly looks (Settings, Look, or in dice.json): everything far more detailed and alive. Sunbeams fan down through the clouds (moonbeams at night, shafts of light under the sea), lit clouds drift in layers, motes of light rise and glint, petals, leaves or snow ride the breeze, cloud shadows cross the land, and at night there's starlight, aurora and the odd shooting star. The worlds are drawn half again as finely, the glass is deeper and catches the light, and what's picked breathes a soft halo (it doesn't jump). On DiceTV, the desktop and the ambient screen. It eases off by itself if the computer can't keep up, and Less motion keeps one still, lit moment.
- Inputs on a PC: DiceOS switches a screen to its other inputs (HDMI, DisplayPort, USB-C) over DDC/CI, so a PC is a KVM switch too; Esc or Home brings DiceOS back. A PC with a USB HDMI-CEC adapter can switch a TV as well. "Get Deskflow" shares this keyboard and mouse with the other computer. Inputs is in Quick access and the Dice Bar now, on the desktop too.
- Inputs can have names of your own ("Work laptop"), and Deuce knows them: "switch to my work laptop", "switch the screen to DisplayPort".
- This computer (Settings, on DiceOS): change the computer's name, time zone, keyboard, Wi-Fi country, SSH and automatic updates after installing. SSH waits for a password of your own.
- dice.json both ways: use one in Settings to change things now, or save this computer's settings as one (no passwords) to set up another the same way. In a browser, it's in Settings, Your settings file.
- More to choose, in Settings and in dice.json: an accent colour of your own, text size (Large and Larger, for across the room), a 12 or 24-hour clock everywhere, °F or °C, and the Look ones above.
- dice.json carries everything else too: sounds, Night light, Less motion, the ambient screen, Deuce (on, talks back), TV setup (live TV service, apps you pay for, antenna tuner) and the desktop (snap windows, hot corner, Home on the desktop).

## 2.1.0

- Deuce, Dice's voice assistant (two pips, like the deuce on a die):
  - Hold the microphone button on the air mouse and talk; let go and it does it. Or press the two dots at the top of DiceTV, or type to it in Search ("Ask Deuce").
  - "Put on the Knicks game": it finds the game on ESPN's scoreboard, which channel has it (MSG for the Knicks at home), the way you can watch that channel (DAZN for MSG, your antenna for ABC, your live TV service…), and opens it after 3 seconds. Back stops it. If it's later, it says when and can remind you 5 minutes before. "What's the score of the Rangers game?" just tells you.
  - Also: "put on MSG", "channel 7", "open Netflix", "play lofi on YouTube", "play Stranger Things on Netflix", "switch to the PlayStation", "turn it up", "mute", "pause", "set a timer for 10 minutes", "wake me up at 7 on weekdays", "turn off in 30 minutes", "what's the weather tomorrow", "find my history essay", "turn off the TV".
  - Understanding what you said happens on the TV (no cloud AI). It talks back (you can turn that off in Settings, Deuce).
- TV channels on DiceTV's Home: ABC, CBS, NBC, FOX, PBS, MSG, MSG Sportsnet, YES, SNY, ESPN, FS1, TNT, NBA TV, NFL Network, MLB Network and more, each opened the real way:
  - free from an antenna, with a tuner on your network like an HDHomeRun (its channels show up as their own tiles, and DiceOS plays them full screen);
  - with your live TV service (YouTube TV, Hulu + Live TV, Fubo, DirecTV Stream, Sling, Optimum, Fios, Xfinity or Spectrum);
  - or in the channel's own app (MSG and YES on DAZN, ESPN in the ESPN app, FOX and FS1 on FOX One, NBC on Peacock, CBS on Paramount+, TNT on HBO Max).
  - TV setup picks your live TV service, the apps you pay for (tried first) and the antenna tuner. X on a channel shows the other ways.
- Inputs: DiceOS as a switch for everything on the TV's HDMI (through HDMI-CEC). Your PlayStation, Xbox and cable box show up; pick one and the TV switches to it, the remote's buttons go on to it, and Home comes back to DiceOS.
- Streaming services are apps now: on DiceOS, Netflix, YouTube, DAZN and the rest open full screen on their own (each signed in once, inside it), not in a browser window. Web apps from the Store do too, on the TV.
- Dice Cloud, like Dropbox but locked:
  - Older versions: putting in a file with the same name keeps the one before (for 30 days, up to 10). Go back to one, or save a copy of it.
  - Deleted files: taking a file out of Dice Cloud puts it in Deleted files for 30 days. Put it back, or delete it for good. They're in the Trash in Files too.
  - Stars, and Recent, Starred and Deleted in the Dice Cloud app.
  - On DiceOS, a Dice Cloud folder in your home folder kept the same both ways, and Pictures backed up into Dice Cloud. It stops and asks if lots of files vanish at once.
  - Your own server: keep your files on a Dice Cloud PC (or any computer running the Dice Cloud server) for as much room as its disk has. Your files move across, still locked, and every computer follows.
- Dice Cloud PC (new): a computer of your own in the cloud. Rent one anywhere, run one line on it, and add it here: its desktop on the TV (in the browser, behind a password), all the room you want for Dice Cloud, and its games in DiceGaming.
- DiceGaming is for the desktop, and cloud first: Xbox Cloud Gaming, GeForce NOW, Amazon Luna and your Dice Cloud PC, with no gaming PC needed. Your own gaming PC is still there, folded away. It's off DiceTV's Home.
- The remote's Back, Home and microphone buttons work on DiceOS (Back held goes Home; Home held opens Quick access).
- Turn off is like a TV now: the screen and the TV go off, and the remote's power button brings DiceOS back. Shutting down completely says how to turn it back on.
- "Press any button to skip" works with the air mouse's OK, and Home starts at the top.
- When DiceOS updates underneath it, the screen picks up the new one by itself.

## 2.0.0

- Dice Cloud keeps your files now: photos, songs, videos and documents, on every computer and TV that shares your Dice Cloud.
  - Each file is cut into 4 MB parts, and each part is locked on your computer, with a key made just for that file, before it leaves. The website only has numbered, scrambled parts.
  - In Files, Dice Cloud is a place like any other: folders, renaming, dragging things in, saving them back to the computer.
  - The Dice Cloud app shows your newest files and how much room is left (100 MB each, to start).
  - Share one file with a link. The key is in the link, after the #, so the website still can't open it. The link works for a week, or until you stop sharing it.
  - On DiceTV: a Dice Cloud row on Home, your cloud photos in Photos, and "Photos in Dice Cloud" as a choice behind the clock.
  - A new Dice Cloud code takes your files with it.
- A real filesystem in the browser (the Dice disk). Photos, songs, videos and PDFs are kept as they are, in the browser's own database, and stay after you close the page. Small text files stay readable by Terminal, Notes and Code, as before.
- Files, rebuilt:
  - Icons or a list, with real thumbnails, a details panel and quick look (left and right go through the pictures).
  - Pick several, drag them onto a folder (or a place on the left) to move them; Alt copies.
  - Copy, cut and paste, rename in place (F2), Delete, Ctrl + A, search the folder or press Enter to look everywhere.
  - A right-click menu, and a Trash that puts things back where they were (on DiceOS too, the standard Linux Trash).
  - With a remote: A opens, X for more, B goes up.
- The Store has real apps:
  - On DiceOS, real Linux apps from Flathub: VLC, Kodi, GIMP, Krita, Blender, LibreOffice, Firefox, RetroArch, Minecraft's Prism Launcher, Steam and Discord on a PC, and thousands more. Search, categories, picks, install with a progress bar, open, remove.
  - They open on top of Dice; Home on the remote (or Super + Esc) closes them and Dice is back.
  - Web apps, everywhere: any website as an app, with its own icon and window. A few good ones to start.
  - Your apps show on DiceTV's Home and in the start menu.
- DiceGaming (new):
  - Play the games on your gaming PC on the TV, streamed over your home network. The PC runs Sunshine and DiceOS runs Moonlight (both free; DiceGaming installs Moonlight for you).
  - Add the PC, pair it with a 4-number PIN, pick a game, pick the picture (720p to 4K) and frames a second. Home on the remote ends it.
  - Xbox Cloud Gaming, GeForce NOW and Amazon Luna open in their own windows (each needs its own account).
  - A Play row on DiceTV's Home.
- The emulator on the website pretends all of this too: a few Flathub apps, a gaming PC with games.

## 1.9.0

- DiceTV's ground is back, as ground: a strip of your world's grass and soil (sand at the beach, snow in the snow, stone in the city) runs under the apps, and the rows start below it on their own frosted glass, so the rows never sit on dirt.
- Opening an app looks better: the app grows out of its own block, its icon stays its own size in the middle, and nothing stretches.
- Little animations, kept small and quick:
  - Buttons dip a little when pressed.
  - Home's blocks settle in one after another.
  - A card on the clock column fades when what it says really changes.
  - Channels dip like a TV changing channel.
  - The on-screen keyboard, the Dice Bar, the emoji picker and pictures in picture slide in.
  - Dice Cloud's sync button turns while it syncs.
  - A wrong PIN gives a little shake.
  None of them bounce up and down. All of them stop with Settings, Look, Less motion, or when the computer asks for less motion.
- New on DiceTV:
  - Picture in picture: go Home while a news channel plays, and it keeps playing in a corner. Pick it to go back to it full screen.
  - Picture off: a black screen while the sound goes on, for the news or the radio while you do something else. It's in Quick settings and search; any button brings the picture back.
  - Last channel: yellow on a remote (Y on a controller) jumps back to the channel you were just on.
  - The Live tile you're on plays, as a little preview of the channel.
  - Lock is in search and, on DiceOS, in Quick settings.
- New on the desktop:
  - A lock screen: Super + L, Lock in the power menu, or Lock in the Dice Bar. Give it a PIN in Settings, You (4 to 8 numbers; type it, or pick the numbers with a remote). Without a PIN, any key opens it. It can lock itself after sleep too.
  - Emoji and symbols: Super + . (or Ctrl + Alt + .) opens a picker that puts what you pick where you were typing. Search it by name. In the Dice Bar, type ":heart" or ":fire".
  - The Dice Bar finds your files by name, and opens them in the right app. On DiceOS it looks through your real Home folder.

## 1.8.0

- DiceTV has a look of its own now, instead of rows of tiles like every other TV:
  - Your world fills the whole screen.
  - The time and today (weather, what's due, music, the sleep timer, the next alarm) run down a glass column on the left.
  - Your apps stand in the world as solid little blocks.
  - Below them, on frosted glass over your world, are the rows: Live, News and Watch, each with its name on the left.
  - What's picked gets a pixel-art frame that moves to it, like a game's menu.
  - The Library uses the same blocks.
- News channels: ABC News Live, NBC News NOW, CBS News 24/7, BBC News, Sky News, DW News, France 24, Al Jazeera English and Bloomberg Television.
  - Each is that channel's own round-the-clock live stream, in YouTube's own player.
  - They're on a News row on Home and in Channels after the pictures, numbered 22 and up, so CH + and −, the numbers and the guide work as for any channel.
  - Play and pause on a remote pause the news. Add any other YouTube channel that streams live (your local news, say) by its channel ID, and Dice Cloud shares the ones you add.
- Watch tiles show each site's own icon on its colour, with a soft glow of it behind. The icons are fetched from the internet; with no internet, the tiles show letters. HBO Max, Hulu and Tubi are there too, and adding one offers Apple TV, Peacock, Paramount+, Crunchyroll, Pluto TV and YouTube Music before "Something else".
- The on-screen keyboard comes up on DiceTV whenever you pick a box to type in, with a remote, an air mouse or a controller. Start typing on a real keyboard (like the one on the back of an air mouse) and it gets out of the way, keeping what you typed, and stays away while you use the keyboard.

## 1.7.0

- Dice Cloud, much more of it:
  - It has its own app: your computers, Dice Drop, what's shared, how much room it takes, older versions, what happened lately and your code.
  - It syncs item by item now. Each note, each Axiom task and class, and each study day is its own item, so a change on the TV and a different change on the laptop both survive. Deleting is a change too.
  - It never loses a change when two computers save at once: the website only takes a save made on top of the version that computer saw, and otherwise it looks again first.
  - Dice Drop: send a link or a note to another computer. Use Dice Cloud, SereneTab's menu ("Send to…") or the Dice Bar ("send example.com"). On DiceTV it pops up as it arrives and opens in SereneTab.
  - Add a computer with a short code. The TV shows 8 letters, and you type them on a computer that already has Dice Cloud: no typing 20 letters with a remote.
  - Your computers are listed with when each was last seen. Rename this one, take one out, or make a new code so a lost computer can't get back in.
  - Older versions: the website keeps the last 5, and you can see what each had and go back to one.
  - It checks for news every 20 seconds (cheaply: "nothing new" is a tiny answer) and syncs a few seconds after anything changes.
  - It now also shares the Watch list, your desktop widgets and sticky notes, and your picture. Any part can be turned off.
- Air mice, like the iPazzPort remote with a keyboard on the back:
  - A big pointer on DiceTV that hides when it's still.
  - Resting the pointer near the end of a row (or the top or bottom of the screen) scrolls it, since air mice have no wheel.
  - The right button goes back on DiceTV, and so do a mouse's own back and forward buttons.
  - F3 and Search open search. The power button sleeps DiceOS, or asks first (Sleep, Turn the TV off, Restart, Shut down), or does nothing.
  - The zoom keys fit the picture to the TV for TVs that cut off the edges (also in Settings, Remotes). On DiceOS they no longer blow the screen up.
  - Settings, TV remote is now Remotes, with an Air mouse part. The keyboard shortcuts sheet lists the air mouse's buttons.
- The fireplace is properly pixelated: the flames are big blocks in a few flat colours, like an old game, moving at a steady 16 steps a second, with chunky logs, a glowing bed of embers and sparks.
- Alarms, in Clock and on DiceTV's Today row. Pick the time and the days, and what wakes you: a chime, Dice Radio, or the fireplace with Dice Radio. DiceOS wakes and turns the TV on through the HDMI cable. OK snoozes for 9 minutes and Back stops it.
- The ambient screen can show your world, a channel (fireplace, aquarium, northern lights, space) or just the clock on black, which is kindest to OLED TVs. Set it in Settings, Look, where "Try it now" shows it.
- Code: a code editor for your own files.
  - Your folders down the side and a tab for each file, with line numbers.
  - Colours for JavaScript, Python, HTML, CSS, JSON, shell and Markdown.
  - Auto-indent, Tab and Shift+Tab, Ctrl+/ to comment lines, and find with Ctrl+F.
  - Run shows web pages, JavaScript (with what it logs) and Markdown beside the code, sealed off from the rest of DiceOS.
  - It uses your real files on DiceOS, and opens ~/code first if there is one.

## 1.6.0

- Numbers read clearly everywhere: the digits (clocks, temperatures, channel numbers) come from a small plain font set in front of the pixel one, so 2, 5 and 6 no longer look like letters.
- TV remotes work. Back, Home, Info, Guide, the four colours (red Channels, green Axiom, yellow Weather, blue Quick settings), channel up and down, play and pause, volume and the numbers all do something, from TV remotes, media keyboards and air mice. Buttons can show as a TV remote's in Settings, TV remote. On DiceOS the TV's own remote works through the HDMI cable (HDMI-CEC), passed on by diced.
- An on-screen keyboard comes up when you type with a remote or a controller (OK on a box to type in; X deletes, Y is a space).
- A little bar shows the volume, the channel or the song when they change.
- Channels: live pictures to leave on, made as they play. A fireplace, an aquarium, rain on a window, the northern lights, deep space, every world and every city, 21 in all. Up and down or CH + and − change channel, the numbers jump straight to one, OK shows the guide.
- DiceTV's Home gets a Live row of channels playing in little tiles; the numbers on a remote tune them.
- Weather: now, the next 12 hours and 7 days, with rain or snow falling behind it.
- Photos: your pictures and screenshots big, with a slow slideshow; postcards from the worlds so it's never empty.
- Sketch: pixel art with a pencil, fill, eraser and picker, by mouse, finger, controller or remote.
- Axiom on DiceTV is a TV guide for school: this week's classes laid out like channels with a line for right now, what's due as big cards (OK ticks one off), tests coming up, and study sessions with a big timer over a fireplace, rain or the sea (with Dice Radio if you like). Classes can have times now (days, from, to, room), on the desktop too. A class starting in five minutes and what's due tomorrow come up as reminders. Adding a task is one question at a time, made for a remote.
- The desktop: drag a window to an edge or a corner to snap it, or hold the pointer on maximise for layouts (halves, thirds, quarters). Four desktops (Ctrl + Alt + ← → or 1 to 4). Overview of every window (Super, F3 or the top-left corner). Alt + Tab. The Dice Bar (Ctrl + Space): apps, settings, sums, "5 km in miles", "timer 10", "todo read chapter 7 friday" straight into Axiom, open windows and web searches. Widgets on the desktop: a clock, the weather, Axiom, music, sticky notes and the computer. Clipboard history (Super + V). Right-click a window's title (keep on top, move to another desktop) or the desktop (widgets, the next world).
- Settings has Desktop and TV remote sections; the keyboard shortcuts sheet lists the desktop's and the remote's buttons too.
- A remote's colour buttons switch DiceTV straight to their app, without asking first.

## 1.5.0

- DiceTV's Home has two new rows under your apps. Today: the time and date, the weather where you are, what's due in Axiom, what's playing (press to play or pause) and the sleep timer. Watch: YouTube, Netflix, Disney+, Prime Video, Twitch and Spotify as plain letters on a colour (nobody's logo), opening in the real browser; add your own site, or a media box at home like Plex or Jellyfin, and press X to take one off.
- The ambient screen: leave DiceTV alone on Home for 10 minutes (or 5 or 30, or never, in Settings, Look) and a big clock comes up over your world, with the date, the weather and what's playing. Any key, button or touch brings DiceTV back without doing anything else.
- A sleep timer (15, 30, 60 or 90 minutes; then the music stops and the screen sleeps), shown in the top bar while it counts down.
- Night light: a warmer screen in the evening, at night only or always, with how warm it is up to you.
- Do not disturb: notifications wait in the list without popping up or chiming. Timers still ring.
- Back up everything to one file, and put a backup back, in Settings, Storage. Your Dice Cloud code stays out.
- Keyboard shortcuts: Ctrl + / (or ?) shows them all, for the desktop, DiceTV, SereneTab and Terminal.
- On DiceOS: Bluetooth in Settings and Quick settings (pair controllers, headphones and speakers; connect, disconnect, forget), and screenshots (Print Screen, or the button in Quick settings) saved to Pictures/Screenshots.
- Taken off DiceTV because they didn't do much on a TV: Friends (the top bar button, the Quick access tab and their search results), the Performance tab (it's still in Settings), the Store and the "For your computer" row (the apps you install on another computer are on the desktop and the website). Library is one list, A to Z.
- Fixed: opening Settings at another section while Settings was already open stayed on the first one. The emulator's volume slider showed empty.

## 1.4.0

- The Dice family. DiceOS is the operating system; with it come DiceWeb (this, in a browser tab), DiceTV (Big screen's new name), Dice Home, Dice Cloud and the Dice Emulator, each with its own mark (the logo die inside a window, a TV, a house, a cloud, a screen).
- Dice Home, for a screen on the wall: a big clock and the date, the weather, the day's Axiom tasks, and buttons for Home Assistant lights, switches, fans and scenes (on DiceOS, through its helper, which keeps the token). It moves a few pixels each minute so the screen doesn't burn in. Open it from the app grid, the menu, or start in it.
- Dice Cloud: notes, Axiom, SereneTab's shortcuts and a few settings stay the same on every computer. Everything is locked with your Dice Cloud code (AES-GCM) on your computer before it goes to the website. Settings, Dice Cloud.
- On a computer running it, it calls itself DiceOS (the start-up word, the welcome, About, the menu); in a browser tab it's DiceWeb.
- SereneTab: suggestions under the address bar as you type (your shortcuts, sites you've been to, or a search), History (Ctrl+H, from the new ⋯ menu), reopen a closed tab (Ctrl+Shift+T), a focus timer on the glass clock (click it for 25 minutes; the ring fills as you go), and Axiom's tasks for today on the new tab page. The shortcut cubes, site tiles, buttons and menus are liquid glass now, like the rest.
- Games is gone.
- Links can open DiceWeb in a place: ?start=tv, ?start=home or ?open=settings:cloud.

## 1.3.0

- Sharper graphics. The backgrounds have about twice the detail, with smooth skies and a soft sun glow instead of dotted ones, and no fine speckle on the land. The covers on Big screen are plain, with no dot pattern.
- A new logo die: drawn flat in the classic isometric view, pixel by pixel, so it reads at 16 pixels (the tab icon, the dock, the Big screen button). The start-up die now lands in the same pose.
- SereneTab replaces Web. It's a proper browser now: tabs, back and forward, an address bar that searches with the engine you pick, and a new tab page in liquid glass over a pixel skyline (New York, London, Santorini or Dubai) under that city's real sun, moon and weather. A glass clock, the weather where you are (Open-Meteo), your shortcuts as a lattice of little cubes, and a note.
- Axiom replaces Calendar: classes, tasks by class, a Today page, a calendar with a dot per class, notes and reminders, in Axiom's Dawn and Calm looks. Anything you had on the Calendar moves across as tasks.
- Games: Algebra Dash, Ball and Wall, Neon Voids and Pixel Lander from dpatel.dev, each in its own window.
- Hovering no longer lifts things up; focus on Big screen grows a little instead.

## 1.2.0

- New backgrounds: each world is now a detailed, calm landscape with nobody in it (no mascots), drawn in layers with depth and light. Small things move: clouds drift, water reflects and shimmers, grass and reeds sway, a windmill turns, snow, leaves and petals fall, fireflies blink at night, and the ice world has an aurora. The same landscape is behind the desktop and Big screen (js/scape.js).
- Cleaner, like Ubuntu: lots comes built in but stays out of the way. The desktop has just your Home folder. The dock is smaller and holds your favourites, and every app is in a full-screen grid behind the button at its left. The clock corner is smaller and on one line. Nothing pops up by itself (friends' pop-ups are off).
- Clean flat icons for the built-in apps, and clean covers for them on Big screen.
- New built-in apps: Calculator, Calendar, Clock (world clocks, timer, stopwatch) and System Monitor (real numbers on Dice).
- Big screen's Home is shorter: your apps, then the apps for your computer.
- On small screens, like the Pi's 7 inch one, the dock moves left so it never runs into the clock.
- js/emu.js: a pretend computer for the Dice emulator on the website. It does nothing unless the emulator opens DiceWeb.

## 1.1.0

- The die is new: a black die with rounded edges and white dots, drawn in 3D and turned into pixel art. It's the logo, the tab icon, the start-up animation (it tumbles in and lands), the icons, and it floats over the worlds and bounces along the desktop.
- DiceWeb now opens on the Desktop. Gaming Mode is now called Big screen.
- Less like a games console: Roll and Bumble's Flight are gone, and so are achievements and levels. Controller buttons are shown by where they are, not as coloured letters. Focused covers get a plain ring instead of a coloured glow and shine.
- Saved settings from 1.0 move across: if DiceWeb used to open in Gaming Mode, it now opens on the Desktop.

## 1.0.0

- DiceWeb: a whole console in your browser. Gaming Mode feels like a Steam Deck: a living pixel world behind Home that changes with whatever you look at, big covers, a menu on the left (M) and Quick access on the right (Q), search (/), and it all works with the keyboard, a controller, the mouse or touch.
- Built-in apps: Roll (the dice game Pig, against any of the friends), Bumble's Flight, Music (Dice Radio writes little chiptune songs as it plays, and you can add your own), Terminal (with a pretend disk), Notes, Files, Web, Store and Settings.
- Desktop mode: windows you can drag, resize and stack, a glass shelf, a launcher, and the friends wandering across the wallpaper. Pick its world in Settings, Look.
- Achievements, friends (the mascots) who say hi and play Roll with you, notifications, a performance overlay, sleep and restart, and day and night that follow the sun.
- On a Raspberry Pi it becomes Dice: the Terminal, Files, Wi-Fi, sound, brightness and power are real.
