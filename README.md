# NoteTaker

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/window-dark.png">
  <img alt="The NoteTaker window: classes listed by day on the left, the key ideas from a physics class on the right" src="docs/images/window-light.png">
</picture>

Records a class, transcribes it, and writes down **the key ideas only**.

Built for a normal school day: a period has a known length, so recording
**stops by itself at the end**, and the notes are written for a secondary
school student, defining new words instead of assuming them.

Works for both kinds of class:

- **In person** — captures your microphone
- **Online** (Zoom, Teams, YouTube) — captures your system audio

And for lessons that are already over:

- **From a video** — paste a YouTube link, or give it a video or audio file

Handles **English and Thai** out of the box, and a Thai class produces Thai
notes. [Adding another language](docs/LANGUAGES.md) takes about a minute:

```bash
notes lang add ja        # then: notes record --lang ja
```

Everything runs **offline on your machine**. No API keys, no subscription, and
no audio ever leaves the laptop.

---

## Quick start

### First time using NoteTaker?

You do not need to know Python or any command-line options:

1. Install NoteTaker with the [installer for your computer](#install). On a
   Mac or Windows it puts a **NoteTaker** icon on your Desktop.
2. Double-click the icon (on Linux, type `notes ui`). NoteTaker opens in your
   web browser.
3. Open **Settings** at the bottom left, click **Check this computer**, and
   follow any fix it shows.
4. Click **New notes**, pick the subject and how long the class is, and press
   **Start recording**.

The first recording downloads the speech model (about 500 MB). The sound is
recorded from the first second either way; the transcript catches up once the
model is ready. A small terminal window opens alongside the
browser: leave it open while NoteTaker is in use.

Prefer typing? Everything works from the terminal too, exactly as before:
see [From the terminal](#from-the-terminal).

### The NoteTaker window

Every class is listed by day on the left. The notes are on the right.

**Start a class.** Choose *In class* (the microphone), *Online* (what the
computer is playing: Zoom, Teams, YouTube) or *Video* (a link or a file).
Recent subjects are one click away, and the class length decides when it
stops by itself.

![Starting a class: subject, length, and Start recording](docs/images/new-notes.png)

**While it records** you see how long it has been going, how long is left,
and the last few things it heard, so you know the microphone is working
without looking at a single setting. If the microphone is silent, or something
goes wrong with the transcript, it says so there and then. **Stop recording** finishes the same
careful way as Ctrl-C: the end of the class is transcribed and the notes are
still written.

![Recording: a large timer, time left, and the last lines heard](docs/images/recording.png)

**Reading notes.** Switch between the notes and the full transcript, copy the
notes, or **Download** them as a PDF to print or send, or as a text file. Notes from a video show when each point was
said; click the time to replay that moment.

**Listening back.** The **Transcript** has the recording above it. Click any
line to hear that moment; the line being played is marked as it goes. Opening
a search result starts you at the right place.

![Listening back: the recording above the transcript, with the line being played marked](docs/images/listen.png)

**Correcting notes.** Something misheard? Press **Edit**, fix it, and
**Save**. You can check the transcript half-way and come back to what you
typed. The version before is always kept, so writing the notes again never
costs you your corrections: **Bring back the version before** is in the editor.

**Tidying up.** The **⋯** menu on a class can **Rename** it, write its notes
again, or **Delete this class**. Deleting asks nothing, because **Undo** is
right there, and a deleted class can still be brought back for 30 days with
`notes undelete`.

![Notes from a video, each point linked to the moment it was said](docs/images/video-notes.png)

**Search everything that was said.** Type in the search box: class names
filter as you type, and **Enter** searches every word said in every class.
Click a line to open the transcript at that moment; for a video, **Play**
opens the video there.

![Search results: every class that mentioned energy, with times](docs/images/search.png)

**Practise for a test.** Open a class and choose **Practise**: one question
at a time, **Space** to see the answer, then **1** (not yet) or **2** (got it).
At the end it offers just the ones you missed. Every answer is your own notes,
word for word. Words to know are ready straight away; **Write practice
questions** adds a question for every key idea, and **Anki** saves the cards
for [Anki](https://apps.ankiweb.net/).

![Practising: a flashcard with its answer showing](docs/images/practise.png)

**A little every day.** **Practise** in the list on the left gathers the cards
from every class, sorted by subject. A card you get right comes back after 1
day, then 3, 7, 14 and 30; one you miss comes back tomorrow. Press **Start**
for today's cards from every subject mixed, 20 at most at a time, or practise
one subject before its test. **All cards** goes through everything in it, due
or not.

![The Practise page: cards due today, and each subject with its own](docs/images/practise-all.png)

**Settings** (bottom left) holds the choices you would otherwise make every
time: the usual class length, who the notes are written for, and the language
to write them in, plus the theme. Under *Advanced*: the notes writer model,
the graphics card, and the startup update check. **Free up space** deletes the
recordings of finished classes older than 30 days, after showing how much that
is; their notes and transcripts stay. The terminal uses the same
settings, so `notes class` records for the length you chose there. A variable
you set yourself, such as `NOTES_CLASS_MINUTES`, still wins, and the page says
so. They are kept in `~/.config/notetaker/settings.json`.

![Settings: class length, reading level and notes language](docs/images/settings.png)

A class that still needs notes has a dot next to it, and **Write up** at the
top of the list writes every waiting class in one go.

![A class recorded for later, ready to be written up](docs/images/waiting.png)

The window fits a narrow screen and follows your computer's dark mode.

![The list, a recording and dark-mode notes in a narrow window](docs/images/phone.png)

#### Good to know

- **It is the same app underneath.** Every button runs the command you would
  type, and the window shows that command when it finishes, so you can learn
  the shortcuts as you go.
- **Nothing leaves the computer.** The window only listens on this computer
  (`127.0.0.1`), needs no internet, and other web pages cannot use it.
- **Closing it is safe.** Press Ctrl-C in the terminal window to close
  NoteTaker; a class that is still recording is stopped and saved first.
  Closing that window by accident is safe too: the recording notices within
  half a minute, stops, saves, and writes its notes.
- **Open it without the icon** with `notes ui`, or **12** in the menu.

### From the terminal

First time? Run `notes`, choose **9. Check that everything works**, and
follow any repair command it prints. Then run `notes` again and
choose **1** for an in-person class or **2** for an online class. Press Enter
at the questions to use the suggested defaults. Keep the terminal open while
recording; press Ctrl-C when you want to stop early.

After setup, one word opens a list. Nothing to remember:

```bash
notes            # opens a menu: pick a number, press Enter
```

```
  1. Record the class I am in — uses the microphone
  2. Record an online class — Zoom, Teams, YouTube
  3. Read my notes — from a past class
  4. Write notes for a past class — if they are missing
  5. Save notes to a file — to share or print
  6. Write up everything I have not done — after school
  7. Record now, write notes later — saves battery in class
  8. Record with more options — language, length, reading level
  9. Check that everything works — microphone, notes writer
  10. Make notes from a video — YouTube link or a video file
  11. Practise for a test — questions from your notes
  12. Open the NoteTaker window — buttons instead of numbers
```

It asks which subject, and how long the class is. Enter is a valid answer to
both. Every action prints the command it ran, so you can skip the menu later:

```bash
notes class      # record a class; stops by itself after 60 minutes
notes later      # record the sound only; write the notes after school
notes catchup    # write notes for every class that does not have them yet
notes now        # record until you press Ctrl-C (a long lecture)
notes online     # record an online class (Zoom/Teams/YouTube)
notes video LINK # make notes from a YouTube link or a video file
notes last       # show the notes from your last class
notes all        # list every class
notes search X   # find where X was said, in every class (with video links)
notes quiz       # practise with questions from your last class's notes
notes quiz --due # practise what is due today, from every class
notes cleanup    # free space: delete old recordings, keep the notes
notes rename physics Physics week 4   # give a class another name
notes delete X   # delete a class; notes undelete brings it back for 30 days
notes check      # confirm your microphone and notes writer work
notes ui         # open the NoteTaker window in your browser
notes update     # update NoteTaker and Python dependencies safely
```

The `notes` launcher checks for updates automatically when it starts. It skips
the check if the checkout has local changes, and continues opening the app if
the network is unavailable. Turn startup checks off in **Settings**, or set
`NOTES_AUTO_UPDATE=0`.

`notes class` **stops on its own** two minutes after the period ends, because
classes overrun and the homework is usually the last thing said. Ctrl-C always
stops sooner. Key ideas also appear live while you record.

If your periods are not 60 minutes, set the usual class length in
**Settings** once. For a single class:

```bash
NOTES_CLASS_MINUTES=45 notes class
```

### A whole day of classes

Transcribing while you record makes the laptop work hard. For back-to-back
periods, record the sound only and write everything up once you are home:

```bash
notes later      # in each class: no model runs, battery lasts
notes catchup    # after school: transcribes and writes up everything
```

`notes catchup` is also the recovery path. If Ollama was not running, or
transcription could not keep up and stopped part-way, the class is picked up
here rather than lost: a transcript that was cut short is redone from the full
recording, so you get the whole class and not just the start. The same goes for
a class where the speech model failed part-way: it stays on the waiting list,
and its recording is never cleaned up, until all of it is written up. A class
that is still being recorded is left alone. The menu tells you when classes are
waiting.

In the window, turn on **Write the notes later** before you start recording,
then press **Write up** at the top of the class list when you get home.

### Videos and YouTube

Missed the class, or the teacher posted it online? Paste the link:

```bash
notes https://www.youtube.com/watch?v=...     # a link is enough
notes video ~/Downloads/week4-physics.mp4     # or a file you already have
```

In the window, choose **New notes**, then **Video**, paste the link (or the
file's full path) and press **Make notes**. In the menu, it is **10. Make notes
from a video**: paste the link (or drag the file into the terminal) and press
Enter.

- **Most video sites work**, not just YouTube: Vimeo, Facebook, school
  platforms, and over a thousand others, via
  [yt-dlp](https://github.com/yt-dlp/yt-dlp). Video and audio **files** work
  too: `.mp4`, `.mov`, `.mkv`, `.mp3`, `.m4a`, and so on.
- **Links need one extra helper** (about 60 MB). The installer offers it, so
  it is ready before your first lesson; if you skipped it, it downloads the
  first time you paste a link. Files do not need it.
- **Subtitles written by the creator are used as the transcript** when they
  are in the language being spoken. They are accurate and instant, which
  matters most for Thai: no waiting several times the video's length for
  transcription. Add `--whisper` to transcribe the sound anyway.
- **Every note says when it was said.** For a link, the time is clickable and
  opens the video at that moment, so anything unclear is one click from a
  replay: `- Energy is conserved ([12:34](https://youtube.com/watch?v=...&t=751s))`.
  A note that cannot be traced to the transcript gets no time rather than a
  wrong one.
- **Videos with chapters get them as headings.** The key ideas are grouped
  under the video's own chapter titles, in order.
- **Only the sound is downloaded**, not the picture, so even an hour-long
  lesson is quick to fetch.
- `--later` saves the sound now and leaves the work for `notes catchup`, the
  same as a recorded class. Each video becomes an ordinary class in
  `notes all`, so `show`, `export` and `summarize --hq` all work on it.
- Giving it the **same link twice** shows the notes you already have instead
  of doing it all again. Add `--again` to start over.
- **Skip the intro or the adverts** with `--from 2:30` and `--to 45:00`. Only
  that part is transcribed, and the timestamps in the notes still match the
  full video, so the links land in the right place.
- **A playlist link does the whole course**, one class per video. `--limit 5`
  does only the first five. If it stops part-way, run the same command again:
  finished videos are skipped. For a long playlist, `--later` downloads
  everything now and `notes catchup` writes it up afterwards.

When a site changes how it works (YouTube does, often), NoteTaker updates the
helper by itself and tries again. Private, members-only and age-restricted
videos cannot be downloaded; download those another way and give NoteTaker
the file. A whole channel is not downloaded either: use one of its playlists. For a stream that is **live right now**, record it with
`notes online` while it plays.

Anything else is passed to the full CLI:

```bash
notes record --title "Physics week 4" --lang th --minutes 50
notes summarize physics --hq
notes export physics -o notes.md
notes export physics --pdf          # to print, or send to a friend
notes summarize physics --rerun --level university   # denser wording
```

`<id>` can be part of the title, so `notes show thermo` works.

<details>
<summary>Full command list</summary>

```bash
notetaker devices                      # which mic / system-audio sources exist
notetaker menu                         # the numbered menu
notetaker ui [--port N] [--no-browser] # the same app as a window in your browser
notetaker check                        # verify audio devices and Ollama
notetaker update                       # update code and Python dependencies
notetaker record [--source mic|system] [--title T] [--live-notes] [--lang auto|en|th]
               [--minutes N]           # stop by itself after N minutes
               [--later]               # record sound only, write notes later
               [--level school|university]
notetaker catchup [--limit N]          # write up every class still missing notes
notetaker video <link-or-file> [--title T] [--lang L] [--later] [--hq]
               [--whisper]             # ignore the video's own subtitles
               [--again]               # redo a video you already have
               [--limit N]             # for a playlist: only the first N videos
               [--from 2:30] [--to 45:00]  # only that part of the video
notetaker list                         # past recordings
notetaker show <id> [--transcript]
notetaker search <words> [-n 5]        # where was this said? every class, with times
notetaker summarize <id> [--rerun] [--hq] [--level school|university]
notetaker export <id> [--md|--txt|--html|--pdf] [-o FILE]
notetaker rename <id> <new title>
notetaker delete <id> [--yes]          # kept for 30 days
notetaker undelete [id]                # bring it back, or list what can be
notetaker lang list|add|edit|remove    # languages your notes are written in
```

</details>

## Who the notes are written for

By default the notes are written for a **secondary school student**: short
sentences, plain words, and every new term defined where the teacher
introduced it. The admin section is called *Homework & reminders*.

The facts do not change with the level. Numbers, units and formulas are copied
exactly at both settings, and inventing homework that was never set is
forbidden at both.

Pick **8. Record with more options** in the menu to change it for one class,
choose it once in **Settings**, or use the command line:

```bash
notes summarize physics --rerun --level university   # denser, assumes more
export NOTETAKER_NOTES_LEVEL=university              # make it the default
```

Adding a language? A pack can carry its own school prompts and headings
(`map_school`, `reduce_school`, `key_ideas_school`, ...). A pack without them
simply uses its normal ones, so nothing you have already written needs
changing. See **[docs/LANGUAGES.md](docs/LANGUAGES.md)**.

### Practise for a test

In the window, open a class and choose **Practise**, or use the **Practise**
page for everything that is due. From the terminal:

```bash
notes quiz                 # questions from your last class, one at a time
notes quiz physics --list  # every question and answer, to read through
notes quiz physics --anki  # flashcards for Anki (File > Import)
notes quiz --due           # today's cards, from every class
notes quiz --subject Physics        # every card from every Physics class
notes quiz --subject Physics --due  # only the Physics cards due today
```

Every answer is a line from your own notes, word for word: the model only
writes the questions, so practising can never teach you something the class
did not say. "Words to know" become flashcards without any model at all.
Questions are saved, so the second time is instant; `--new` writes fresh ones.

Answers in the terminal and in the window count towards the same schedule.
Going round the same cards again on the same day does not push them further
away. If you correct a note, its old question goes, and the rest keep their
progress.

### Notes in another language

Learning from an English video but want Thai notes? Ask for them:

```bash
notes video https://youtu.be/... --notes-lang th
notes record --notes-lang th              # works for any class
export NOTETAKER_NOTES_LANGUAGE=th        # or make it the default
```

The menu asks too (Enter keeps the language of the lesson), and
**Settings** can make it the default. The notes are
written and checked against the transcript in the language spoken, then
translated as the last step, so translating cannot add points nobody said.
Numbers, units and formulas must come through unchanged: a line where they do
not is left in the original language rather than risk a wrong figure.

## Languages

Transcription already works for ~100 languages with no setup, because that is
Whisper. A **language pack** decides what language your *notes* are written in.

```bash
notes lang list          # what you have
notes lang add ja        # add Japanese
notes lang edit ja       # translate the prompts (recommended)
```

Packs are JSON files in `~/.config/notetaker/languages/`. You can also override
the built-in English or Thai prompts to suit your subject. A malformed pack is
skipped with a warning rather than crashing, so a typo cannot cost you a
lecture. See **[docs/LANGUAGES.md](docs/LANGUAGES.md)**.

---

## Install

Runs on **Windows 10/11**, **macOS** and **Linux**.

**Not comfortable with the terminal?** Download NoteTaker
([Code > Download ZIP](https://github.com/ProjectDEV-git/Notes/archive/refs/heads/main.zip)),
unzip it, and double-click the installer for your computer:

| Computer | Double-click | If it is blocked |
|---|---|---|
| Mac | `Install NoteTaker.command` | Right-click it, choose **Open**, then **Open** again (only the first time) |
| Windows | `Install NoteTaker (Windows).cmd` | Click **More info**, then **Run anyway** |

It explains each helper app it needs in plain words, asks once, installs them
all, and puts a **NoteTaker** icon on your Desktop. After that you never need
the terminal: double-click the icon and the NoteTaker window opens in your
browser. Typing still works too: `notes` opens the numbered menu, and every
command below is unchanged.

On Windows you can also paste one line into PowerShell:

```powershell
irm https://raw.githubusercontent.com/ProjectDEV-git/Notes/main/install.ps1 | iex
```

On a Mac or Linux, one command sets up everything, including ffmpeg, Ollama and the summary model:

```bash
curl -fsSL https://raw.githubusercontent.com/ProjectDEV-git/Notes/main/install.sh | bash
```

That downloads NoteTaker to `~/NoteTaker` and installs it. To put it somewhere
else, set `NOTETAKER_DIR=~/somewhere-else` first.

Prefer to read the script before running it? Clone first, which is the same
install either way:

```bash
git clone https://github.com/ProjectDEV-git/Notes.git ~/NoteTaker
cd ~/NoteTaker && ./install.sh
```

It asks before installing anything and prints every command it runs, including
each `sudo`. It detects apt, dnf, pacman, zypper, apk and Homebrew, adds the
`notes` command to your PATH, and finishes by checking that recording and
note-writing actually work.

```bash
./install.sh --yes          # install everything without asking
./install.sh --no-install   # only check, install nothing
```

### Staying up to date

NoteTaker updates itself when you start it. There is nothing to run. To
update only when you choose, turn the check off in **Settings**.

```bash
notes update              # update right now
NOTES_AUTO_UPDATE=0 notes # skip the check this once
```

Updates are fast-forward only, so local commits and uncommitted changes are
never overwritten: a modified checkout is left completely alone. System tools
such as ffmpeg and Ollama are never touched.

Every step is time-limited, so a captive portal or dead wifi costs a few
seconds and then gets out of the way. **An update can never stop you
recording a class.**

Already have your own setup? `notes check` tells you what is missing and the
exact command to fix it.

The Whisper model downloads itself on first run (~500 MB).

### On a Mac

NoteTaker needs a few free helper apps. You do not need to know what they
are: the installer lists them in plain words, asks **once**, and installs all
of them.

| Helper | What it does |
|---|---|
| Homebrew | installs the free tools below |
| Python | runs NoteTaker |
| FFmpeg | records the sound |
| Ollama | writes your notes, offline (a llama icon in the menu bar) |

What to expect, so nothing is a surprise:

- A window may ask to install **command line developer tools**. Click
  **Install** and wait; Homebrew needs them.
- When asked for a **password**, type your Mac login password. Nothing appears
  while you type; that is normal.
- The installer records a few seconds at the end, so macOS asks for the
  **Microphone** now rather than during your first class. Click **Allow**.

If you clicked *Don't Allow* earlier, NoteTaker notices the recording is
silent within a minute and **opens the right settings page for you**. Turn on
your terminal there, quit it with Cmd-Q, and open it again.

**Online classes** (Zoom, Teams, YouTube) need one extra free helper,
BlackHole, because macOS cannot record what the speakers play. Choose
**2. Record an online class** in the menu, or run:

```bash
notes setup-online
```

It installs BlackHole, opens Audio MIDI Setup, and walks you through it one
click at a time. Then it records a short test while you play any video, so
you know it works before the class.

### On Windows

The installer uses **winget**, Microsoft's own app installer, for Python,
FFmpeg, Git and Ollama. If winget is missing it opens the Microsoft Store on
*App Installer*: click **Get**, then run the installer again.

- If the microphone is blocked, NoteTaker opens
  *Settings > Privacy & security > Microphone* for you. Turn on **Let desktop
  apps access your microphone**.
- **Online classes** use Windows' hidden *Stereo Mix* recorder.
  `notes setup-online` opens the Sound window and shows the three clicks
  needed to switch it on. If your laptop has no Stereo Mix, it points you to
  the free VB-CABLE instead.
- Recordings are kept in `%LOCALAPPDATA%\NoteTaker`, which OneDrive does not
  upload.

---

## How it works

```
microphone ─┐
            ├─> ffmpeg ─> 30s chunks ─> faster-whisper ─> transcript.jsonl
system audio┘                                                    │
                                                                 v
                                              map-reduce over ~3 min windows
                                                    (local Ollama)
                                                                 v
                                                            notes.md
```

A 50-minute lecture is far too long to summarize in one pass, so it is split
into windows, each reduced to a few points, then consolidated and deduplicated.
Administrative asides ("the exam is on Friday") are separated from the actual
content.

Recordings live in `~/.local/share/notetaker/sessions/<id>/`
(`%LOCALAPPDATA%\NoteTaker\sessions\<id>\` on Windows):

| file | what it is |
|---|---|
| `audio.wav` | the recording, kept so you can re-run `--hq` |
| `transcript.jsonl` | timestamped transcript, written as the class happens |
| `notes.md` | the key ideas |
| `notes.previous.md` | the notes before they were last changed |
| `quiz.json` | the practice questions written for the class |
| `practice.json` | which cards you know, and when each comes back |
| `video.json` | for a video: its link, chapters and any `--from` offset |

Deleted classes wait in `deleted/`, next to `sessions/`, for 30 days.

---

## Performance on this machine

Measured on an Intel Core 5 120U (12 threads, **no GPU**).

**Transcription** — real-time factor measured with the `small` model:

| language | RTF | meaning |
|---|---|---|
| English | **0.62 – 0.82** | keeps up with a live lecture, with headroom |
| Thai | **~4.9** | roughly 5x slower than real time |

Thai is much harder for Whisper on CPU. Recording still works and **nothing is
lost** — chunks queue on disk and are transcribed after you stop — but a
50-minute Thai lecture needs a long catch-up once you press stop. The app warns
you when it starts falling behind. For Thai, consider recording and then
walking away while it finishes.

`large-v3-turbo` (via `--hq`) is *not* slower than `small` on Thai here (RTF
4.94 vs 4.88) and is meaningfully more accurate, correctly recovering words like
นักศึกษา and พืช that `small` mangles. Character accuracy against a known
reference: 89.1% for `small`, 90.8% for `large-v3-turbo`.

**Summarization** — model choice matters enormously on CPU:

| model | result |
|---|---|
| **llama3.2:3b** | **63s for a 3-minute lecture. Clean bullets, correct Thai. Default.** |
| qwen3:4b | timed out at 300s. Narrates instead of answering, replies in English to Thai input |
| qwen3:8b | 1.6 tok/s, roughly 25 minutes for a 50-minute lecture |
| qwen3:0.6b | fast, but echoes the transcript instead of summarizing it |

The qwen3 family is reasoning-first. Even with `think=false` it spends its
token budget on chain-of-thought instead of answering, so a **non-reasoning
instruct model is the right choice here**. Change it in **Settings**
(*Advanced*), with `--model`, or with `NOTETAKER_SUMMARY_MODEL`.

### With an NVIDIA graphics card

Transcription uses an NVIDIA graphics card by itself when it can, which is
several times faster than the processor and matters most for Thai. The card
also needs NVIDIA's maths libraries (about 1 GB). `notes check` shows a
*graphics card* row when it finds a card, with the exact command to install
them if they are missing. Before using the card NoteTaker does a one-second
test run; if anything fails, it uses the processor as before, so the card can
never stop a class being recorded. Turn it off in **Settings** (*Advanced*)
or with `NOTETAKER_DEVICE=cpu`.
Macs use the processor (faster-whisper has no Apple GPU support).

### Verified on a real recording

Tested end to end on a genuine 10-minute university lecture (Aristotle's logic),
captured through system audio exactly as an online class would be, then
re-measured under the current school-level defaults:

| stage | result |
|---|---|
| recording | 10:48 captured, 123 segments, duration reported correctly |
| transcription | kept up live; ~90 s to drain the backlog after stopping |
| summarizing | 3-6 min across 4 map-reduce windows |
| **output** | **1130 words -> ~130 words (~12% of the transcript)** |

The notes correctly picked up the Physics/Metaphysics split, the discussion of
first causes, and the exoteric/esoteric distinction, all genuinely said.

This recording is also what exposed two real defects, both since fixed: the
model narrated the lesson ("the teacher talked about...") despite every prompt
forbidding it, and it turned words the transcriber mis-heard into confident
vocabulary definitions.

The first is now filtered in code. The second is only discouraged by the
prompt, so it can still happen: a transcription error that looks like a term
may reach "Words to know" with an invented meaning. **Check anything that
matters against the transcript** with `notetaker show <id> --transcript`.

### Measured on a real class

Timed end to end on this CPU with `llama3.2:3b`, on a 41-minute class
(14 map-reduce windows), summarizing the whole transcript for real:

| after the bell | time | speedup |
|---|---|---|
| without live notes | 12.8 min | — |
| **with live notes on** | **7.0 min** | **1.84x** |

Both produced equivalent notes (38 vs 37 points). Live notes do the per-window
MAP work *during* the lesson, so only the final minutes and the merge are left
once the class ends.

Scaling by window count, a full 60-minute class is roughly **18 minutes**
without live notes and **10 minutes** with. The remaining time is the merge
step, which cannot start until the class is over.

Component costs, for reference:

| step | cost |
|---|---|
| one MAP window | 13 s |
| one REDUCE (20 points) | 79 s |

If that wait matters, record with `notes later` and run `notes catchup` once
for the whole day rather than waiting after each period.

---

## Known limitations

- **Thai transcription runs ~5x slower than real time** on this CPU, so it
  cannot keep up live. Nothing is lost: the chunks queue on disk, and if the
  wait after stopping is still not enough they are kept for `notes catchup`.
  For a full Thai class, `notes later` is the better choice. English is fine
  live.
- **For Thai, prefer `--hq`.** `large-v3-turbo` costs no extra time over `small`
  on Thai and is noticeably more accurate.
- **Thai summaries occasionally invent a term.** Observed "Kleorophil pars" in
  place of a real word. Check anything that matters against the transcript.
- **"Words to know" can contain an invented definition.** School notes are
  asked to define new words, so a word the transcriber mis-heard can arrive
  looking like real vocabulary and be given a confident meaning. The prompts
  discourage this, but a small model still does it occasionally. Glance over
  that section before revising from it.
- **System audio captures everything you can hear.** Mute unrelated tabs before
  recording an online class, or you will get their content in your notes.
- **Notes do not appear the moment class ends.** Merging a full class takes
  roughly 10 minutes on this CPU with live notes on, or 18 without. That is
  longer than a break, so do not stand waiting for it. Either walk away and
  read the notes later, or use `notes later` and write up the whole day at
  once with `notes catchup`.
- Summarizing is CPU-bound and will make the laptop warm. A faster machine, or
  a smaller model via `--summary-model`, cuts the wait proportionally.
- **Recordings are kept until you clean up.** A one-hour class keeps about
  115 MB of audio so `--hq` re-runs stay possible. `notes cleanup` deletes
  the recordings of finished classes older than 30 days (`--older-than 7`
  to change), keeping every note and transcript. It asks first, and never
  touches a class that still needs `notes catchup`.
- **macOS needs a loopback driver for online classes.** BlackHole or similar;
  see Install. In-person recording works with no extra setup.
- **Windows needs Stereo Mix (or VB-CABLE) for online classes.** Many
  laptops hide it; `notes setup-online` shows how to switch it on. In-person
  recording works with no extra setup.

## If something goes wrong

**"no 'system' source available"** — run `notes check`. On Linux your machine
exposes no `.monitor` device; on macOS you need a loopback driver
(`brew install blackhole-2ch`); on Windows, `notes setup-online` switches on
Stereo Mix.

**Recording is silent** — for online classes, make sure the audio really is
playing through the sink you selected. `notetaker devices` marks the default.

**Not sure what is wrong** — run `notes check`. It tests every part and prints
the exact command to fix whatever is missing.

**"cannot reach Ollama"** — open the Ollama app (Mac, Windows) or run
`ollama serve` (Linux). Your transcript is already
saved; run `notetaker summarize <id>` once Ollama is up.

**Notes look wrong** — check the transcript first with
`notetaker show <id> --transcript`. The summary can only be as good as the
transcription.

---

## Development

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest tests/ -q      # full suite
```

Tests that need audio hardware or Ollama skip themselves when unavailable.
`docs/BUILD_PLAN.md` documents the design decisions and the traps involved.
