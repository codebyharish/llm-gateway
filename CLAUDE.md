# LLM Gateway: instructions for Claude Code

## 0. My goal, in my own words

- I'm focusing on real users, for my resume.
- Make it very simple and clean, with a very attractive UI.
- Keep the Git repository very simple, so users can understand it and download the app. Use branches well:
  one branch per step, merged into `main`.

This file is the full plan. If `SPEC.md` or the README disagrees with it, this file wins.

## 1. What we are building

A free Windows app that anyone can download, open and use. The user adds their own AI keys once and
then chats without interruption. When one AI's limit is over or it is down, the app moves to the next
one by itself and says so.

**Problem:** free AI limits run out in the middle of work, every AI has a different website and format,
and nobody can see what they used or spent.

**Users:** the public, starting with my classmates. Many are not experts. They must be able to:
1. Download one file from the GitHub Releases page.
2. Double-click it and install. No Python, Node, Docker, terminal or account.
3. Get a real answer from a real AI in under 5 minutes, without asking anyone for help.

Everything runs on the user's own computer. We have no server, so their keys and chats never reach us.

**Not in scope:** training models, RAG, agents, payments, a mobile app.

## 2. How to work with me

I am a student. I am new to Claude Code, I use Windows, and I must explain this project in interviews.

1. **Ask everything once, at the start.** Before coding, check my laptop yourself for what is already
   installed (Python, Node, Git, Ollama, free disk space). Then send me one message with:
   - tools I must install, with the official link and why each one is needed
   - the AI keys I need, which are free, and exactly where to get each one
   - the libraries you plan to add
   - the visual direction from section 6, with one sample screen
   - any other question, each with your recommended answer
2. **Then build the whole project.** After I answer, do every step in section 9 in order, without
   stopping for my OK between steps. Don't skip ahead: a step's tests must pass before the next begins.
3. **Build the real thing.** The app has no fake AIs, sample data, placeholder buttons or "coming soon"
   screens. Every feature a user can see must work with a real AI. Before starting step 3, have at least
   two real AIs working: Ollama on my laptop and one with a free key. If a key for another AI is
   missing, leave that AI out of the app until it has been tested for real, and tell me at the end.
   Recorded replies are allowed only inside `tests/`, because automatic tests must be free and give the
   same result each time.
4. Stop only if nothing useful can continue, or if the next action costs money, deletes my data, or
   publishes something.
5. Write tests first for anything about keys, limits, switching or money.
6. Run the tests, then try the feature with a real AI, using short messages to save my free limit. For
   screens, open the app and look at it. Never say something works if you did not run it.
7. Commit after each finished step with a clear message, and update the ticks in section 9. If the
   session ends, continue from the first unticked step. Ask before pushing to GitHub.
8. **At the end,** give me what works, what does not, what only I can do, and how to try each feature.

If I ask a question while you work, answer it like I'm 5, starting with the problem.

**Help me learn it.** After each step, add a short part to `LEARN.md`: the problem, how we solved it,
which file to read, how to break it, and 3 interview questions with the answers at the bottom of the
file. Use the canteen story: apps are kids, AIs are cooks, the gateway is the helper at the counter,
tokens are coins.

**Parts I will rewrite myself later.** Build these fully, but keep each in its own small file with its
own tests, so I can delete the code and write it again for practice:
- `hold` and `settle` in the token limiter (step 5)
- precision and recall in the privacy check (step 7)

## 3. Where the code is now

- `app/router.py`: tries AIs in order until one answers. `app/cooldown.py`: who is resting
- `app/errors.py` and `app/explain.py`: why an AI failed, and how we say it to a person
- `app/usage.py` and `app/db.py`: one SQLite row per request, without message text
- `app/providers/`: the real AIs. `app/catalog.py`: which ones the app offers
- `app/keys.py`: Windows Credential Manager. `app/security.py`: keeps websites out
- `app/core.py`: puts the parts together. `app/main.py`: web endpoints
- `app/limits/`: hold and settle. `app/openai_api.py` and `app/app_keys.py`: the door for other apps
- `app/privacy/`: finds private details and swaps them for labels. `tools/score.py`: precision and recall
- `app/saved/`: finds an old answer for a repeated question
- `app/prices.json`: prices with the date they were checked
- `installer/`: makes the setup file. `app/clean_up.py`: removes keys and data. `app/updates.py`: newer version?
- `server/`: the team version. `compose.yaml` starts it
- `app/window.py`: opens the window. `web/src/`: the screens. `web/src/tokens.css`: colours and fonts
- `tests/fakes.py`: the pretend AIs. They are never part of the app

## 4. Tech

- **App core:** Python 3.11+, FastAPI, httpx, SQLite, pytest
- **UI:** React, TypeScript, Vite, Tailwind, in `web/`. FastAPI serves the built files.
- **Window:** pywebview, so it opens as a normal app window and not a browser tab
- **Keys:** Windows Credential Manager through the `keyring` library
- **Installer:** PyInstaller and Inno Setup, installing for the current user so no admin rights are
  needed
- **Server version (step 12):** Docker, PostgreSQL and Redis. Keep storage, limits and keys behind small
  interfaces from the start, so both versions share one core.
- **Data folder:** `%LOCALAPPDATA%\LLMGateway`. Updating the app must keep the user's data.

List every library in the first message. If you need another one later, pick a well-known one and note
why. Prefer simple code I can read over clever code.

## 5. Screens

1. **First-time setup.** Two clear choices:
   - *Use a free online AI:* a short guide with a button that opens the official key page, a box to
     paste the key, and "Test key", which makes a real call.
   - *Use an AI on this computer:* finds Ollama if it is installed, or links to its official download.
     Shows the model's download size and whether this computer has enough memory before starting.
2. **Chat.** The main screen: streaming answers, stop, copy, retry, new chat, Markdown and code blocks.
   Under each answer, a small line shows which AI answered. After a switch it says so plainly, for
   example: "Gemini's limit is over, so Claude answered." Old chats are listed and can be searched and
   deleted.
3. **My AIs.** One card per AI: name, model, last 4 characters of the key, and a status of Ready,
   Resting (with time left), Key problem or Paused. Change the order by dragging and also with up and
   down buttons. Test, pause and remove. Pausing the first AI is also how I demo switching.
4. **Usage.** Requests, tokens, cost, times a backup saved me, and time to first word. One simple chart
   per day and a table of recent requests.
5. **Connect other apps.** Create or delete a gateway key for each app, set its tokens-per-minute limit,
   and copy the address and a short example. This lets other tools that accept an OpenAI-format address
   use the gateway while it is open.
6. **Settings.** Light or dark, private data hiding, save chats or not, export or delete all my data,
   version and "Check for updates".

## 6. UI quality

The UI must feel calm, fast and finished, not like a college demo or a template.

- Propose one visual direction in the first message: colours, font, spacing and one sample screen. After
  I agree, save it as tokens in one file and use only those.
- One accent colour. No purple gradients, glass effects, emoji used as icons, or cards inside cards.
- Chat comes first. Everything else stays out of the way.
- Every screen needs all of its states: empty, loading, error and success. An empty screen says what to
  do next.
- Errors say what happened and what to do. Good: "This key was refused. Check that you copied all of
  it." Bad: "Error 401".
- Simple English everywhere. Say "limit is over", not "rate limited" or "429".
- Works in a small 480 px window and full screen. Light and dark mode.
- Works by keyboard, with visible focus, labels on every field and WCAG AA contrast. Never use colour
  alone to show a status.
- Nothing jumps while an answer streams. If the user scrolls up, don't pull them back down.
- The window appears quickly. If starting takes longer than 2 seconds, show a loading screen.
- Check every changed screen in the real app, small and full size, before calling it done.

## 7. Gateway rules

**Switching**
- Move to the next AI for: limit over, out of credit, provider down, network problem, timeout, or a
  refused key. Some providers report "out of credit" as a normal 400 error, so read the error type and
  not just the number.
- Don't move on if the request itself is wrong, such as a message that is too long or badly formed.
  Tell the user. If another AI of theirs accepts longer messages, suggest it.
- **Cooldown:** after a limit error, skip that AI until the time it gives in `Retry-After`. If it gives
  none, wait 60 seconds, then double each time up to 15 minutes. A refused key is skipped until the
  user fixes it.
- If every AI is resting, say which one is back first and when. If there is no internet, say so, and use
  Ollama if it is ready.
- When streaming, switch only before the first word is shown. If it breaks after that, keep the partial
  answer, say it stopped, and offer retry. Never join two AIs' answers together.
- Send the whole conversation to the next AI, so it knows what was being discussed.

**AIs**
- Start with Ollama and one AI with a free key. Then add the others one at a time: Gemini, Groq,
  OpenRouter, OpenAI and Anthropic.
- Before writing each one, read its current official docs. Don't use model names, prices, limits or
  error formats from memory.
- Get the model list from the provider when it offers one. Prices live in config with a "checked on"
  date. An unknown price shows as "unknown", never 0.
- Each user uses only their own keys. Never ship my keys inside the app, never pool keys, and never help
  someone use many accounts to get around a provider's free limit.

**Token limits**
- Each connected app has its own tokens-per-minute limit, so one runaway tool can't use up everything.
  The user can also set a daily limit for the whole app.
- Before a request, hold an estimate. After it, settle to the real number. If it fails or is stopped,
  give back what was not used.
- Many requests at the same moment must not pass the limit. Test this with 20 at once.

## 8. Safety rules: never break these

Strangers will trust this app with their keys. A leaked key can cost them real money.

- Keep AI keys only in Windows Credential Manager. Never in SQLite, files, logs, errors or Git.
  The server version reads them from environment variables instead.
- After saving, never show a key again. Show only the last 4 characters.
- Never put message text in logs, errors or the usage table. Chats are saved only in the user's data
  folder, and only if saving is on.
- Send nothing to us: no analytics, tracking or crash uploads. The app may contact only the AIs the user
  added, Ollama, and GitHub to check for updates.
- Listen only on `127.0.0.1`. Websites open in the user's browser must not be able to use the app: check
  the `Host` and `Origin` headers, use a random token for the app's own window, and require a gateway
  key for other apps. Test all three.
- Store only a hash of gateway keys. Show a new one once.
- Clean Markdown before showing it, so an answer can't run code. Open links in the normal browser.
- "Delete all my data" really removes the chats, usage, saved answers and saved keys. Uninstalling asks whether to
  remove them too.
- `.env`, database files and keys are never committed. Never ask me to paste a real key into this chat.
  I will add real keys in the app or in `.env` myself.

## 9. Steps

Tick a step only when every "done when" check has really passed. If a check needs me or a classmate,
write "waiting for Harish" beside the step and go on to the next one.

- [x] **1. Switch to a backup AI**
- [x] **2. Record every request**
- [x] **3. Real AIs and safe keys.** Ollama and one free online AI, keys in Credential Manager, fake AIs
      moved to `tests/`, streaming and cooldown.
      *Done when:* both give real answers, and pausing the first makes the second answer.
- [x] **4. The real UI.** Setup, chat, My AIs and Settings, in its own window.
      *Done when:* the first AI is paused in the middle of a chat, a message is sent again, and the next
      one answers with a clear note.
- [x] **5. Connect other apps and token limits.** Hold an estimate, then settle to the real number.
      *Done when:* a real outside tool works with a gateway key, 20 requests at once stay inside the
      limit, and stopped requests give tokens back.
- [x] **6. More AIs and the Usage screen.** Groq and OpenRouter wait for keys, see `WAITING` in
      `app/catalog.py`. OpenAI and Anthropic need paid keys.
      *Done when:* every AI shown in the app has answered a real message and has tests.
- [x] **7. Hide private data.** Optional switch that replaces emails, Indian phone numbers and API keys
      before a message leaves. The user sees what was hidden.
      *Done when:* a script tests 100 or more labelled lines and prints precision, recall and misses.
- [x] **8. Reuse old answers (semantic cache).** The exact same question first, then similar questions
      using embeddings from a small Ollama model. Without Ollama, only exact matches are used. Off by
      default. A reused answer is labelled "Saved answer" and has an "Ask again" button.
      *Done when:* a script tests 100 or more question pairs, including close ones that need different
      answers ("refund for order 12" and "refund for order 13"), and prints how often a wrong answer was
      reused, tokens saved and time saved.
- [ ] **9. Installer.** One setup file, Start menu shortcut, clean uninstall, update check, and a GitHub
      Actions job that builds it.
      *Done when:* it installs and gives a real answer on a Windows computer that has no Python or Node,
      and installing a newer version keeps chats and keys.
      *Waiting for Harish:* one real computer without Python or Node. Everything else passed.
- [ ] **10. Public release.** README with one screenshot, one short GIF, a big download link, a privacy
      note and a licence. Show me everything, then ask before publishing.
      *Done when:* 5 people install it without my help, and I have written down what confused them.
      *Waiting for Harish:* 5 people install it. Version 0.1.0 is public since 2026-12-27.
- [x] **11. Measure it.** A script for the delay the gateway adds and how fast the app opens.
      *Done when:* the numbers in the README come from that script.
- [x] **12. Server version for a team.** Not online. Harish decides about hosting. The same gateway core without the chat screens, started with
      `docker compose up`. Usage in PostgreSQL, token limits in Redis, AI keys from environment
      variables, one gateway key per team, and a health check. It listens only on this computer by
      default. Tell me the hosting choices and costs, and ask before putting it online.
      *Done when:* two copies run together and share one token limit, one copy is stopped during a load
      test, and the result is written down.
- [ ] **13. Bonus, only if I ask.** A Mac version.

**Windows warning:** a new app without a paid signing certificate may show "Windows protected your PC".
Explain this honestly in the README, publish the file's SHA-256, and never tell people to turn off their
antivirus. Tell me the current free and paid signing options in the first message.

## 10. Honest numbers

No number goes in the README or on my resume unless a script or real users produced it. Say what is not
built yet. Don't call this "production-grade" or "enterprise".

## 11. Commands (Windows, for developers)

- Run from source: `run.bat`
- Tests: `.venv\Scripts\python -m pytest -q`
- Real AIs, using the keys in `.env`: `.venv\Scripts\python -m tools.check_real_ais`
- Limits and outside tools, with real AIs: `.venv\Scripts\python -m tools.check_connect`
- Score of the privacy check: `.venv\Scripts\python -m tools.check_privacy`
- Score of saved answers: `.venv\Scripts\python -m tools.check_saved_answers`
- The numbers in the README: `.venv\Scripts\python -m tools.measure`
- Team server: `docker compose up -d --wait`, and its load test: `.venv\Scripts\python -m tools.load_test_server`
- UI: `cd web`, then `npm test`, `npm run build`, or `npm run dev` beside `.venv\Scripts\python -m tools.dev`
- Installer: `.venv\Scripts\python installer\build.py` puts the setup file in `dist/`. GitHub builds it too, and a tag
  such as `v0.1.0` makes a draft release

Keep `run.bat` working by double-click after every step. Update sections 3 and 9 and this list when
they change, and keep this file short.
