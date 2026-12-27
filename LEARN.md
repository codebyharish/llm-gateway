# Learn this project

The story: **apps are kids, AIs are cooks, the gateway is the helper at the counter, tokens are coins.**
Each part has the problem, how we solved it, which file to read and how to break it. The interview answers
are at the bottom.

## Step 1. Switch to a backup AI

**Problem.** A kid orders lunch, but the cook has run out of food. The kid goes hungry, even though
another cook is free.

**How we solved it.** The helper keeps a list of cooks and asks them in order. If a cook says "no food
left", the helper asks the next one and tells the kid who cooked. If the *order* makes no sense, the helper
gives it back, because no cook can fix a bad order. Once the first spoon is served, we never change cooks.

**Read.** `app/router.py` (the `answer` function), then `app/cooldown.py`.

**Break it.** In `app/errors.py`, add `Reason.LIMIT` to `_REQUEST_IS_WRONG` and run the tests. Now nobody
gets a backup.

**Interview questions**
1. Why do you not switch AIs after the first word is shown?
2. What does the app do when a provider gives no `Retry-After` time?
3. Why does a "message too long" error not go to the next AI?

## Step 2. Record every request

**Problem.** Coins disappear and nobody knows who spent them.

**How we solved it.** The helper writes one line in a notebook for each order: which cook, how many coins,
how long it took. The helper never writes down what the kid said.

**Read.** `app/usage.py`, and the `finally` part at the end of `answer` in `app/router.py`.

**Break it.** Change `cost: float | None = None` to `= 0` in `app/usage.py`. A test fails, because "unknown"
and "free" are different things.

**Interview questions**

4. Why is the row saved in a `finally` block?
5. Why is an unknown price saved as empty and not 0?
6. How do you prove that message text is never saved in the usage table?

## Step 3. Real AIs and safe keys

**Problem.** Each cook speaks a different language, and each needs a secret password. If someone steals the
password, they can eat on your money.

**How we solved it.** Each cook gets a small translator file, so the helper hears the same words from all of
them. Passwords go in the Windows safe (Credential Manager), never in our notebook. The door also has three
guards, because any website you open can knock on `127.0.0.1`: *Host* (is this our address?), *Origin* (which
website sent you?) and a random *token* that only our own window knows.

**Read.** `app/providers/read_error.py`, `app/keys.py`, then `app/security.py`.

**Break it.** In `app/security.py`, make the Origin check always pass. `test_websites_are_refused` fails.

**Interview questions**

7. Why is the HTTP status number not enough to know what went wrong?
8. The app only listens on `127.0.0.1`. Why does it still need the Host and Origin checks?
9. Why does the app try a key with a real call before saving it?

## Step 4. The real UI

**Problem.** A clever kitchen is useless if kids cannot read the menu. Most of our users are not experts.

**How we solved it.** One window, chat first. The screen draws words as they arrive, and when the cook changes
it draws a line across the chat that says so. Colours and fonts live in one file, so every screen matches.
Answers are Markdown, and Markdown from a stranger can hide code, so we never turn it into real HTML.

**Read.** `web/src/useChats.ts` (how an answer arrives), `web/src/Answer.tsx` (safe Markdown) and
`web/src/tokens.css` (all colours).

**Break it.** In `web/src/ChatScreen.tsx`, make `follow.current` always true. Now scroll up while an answer is
coming: the screen pulls you back down.

**Interview questions**

10. An AI's answer contains `<script>`. Why does it not run?
11. How does the screen show words before the answer is finished?
12. Why do we not load pictures that are inside an answer?

## Step 5. Connect other apps, and token limits

**Problem.** Other kids want to use our helper too. One greedy kid could spend everybody's coins, and we only
know the real price *after* the meal is cooked.

**How we solved it.** Each kid gets their own card (a gateway key) and their own coins per minute. Before the
meal the helper **holds** enough coins for the biggest possible price. After it, the helper **settles**: keeps
the real price and gives the rest back. If the meal fails or the kid leaves, the unused coins go back too.
We keep only a fingerprint (hash) of each card, so nobody can copy a card from our notebook.

**Read.** `app/limits/hold_settle.py` (rewrite this one yourself!), then `app/limits/guard.py` and
`app/openai_api.py`.

**Break it.** In `hold`, remove `with self._lock:` and imagine 20 requests that all look at the free room before
any of them takes it. Then make `settle` do nothing and run `tests/test_hold_settle.py`.

**Interview questions**

13. Why hold an estimate first? Why not just count tokens after each answer?
14. What does the lock in `hold` protect?
15. Why is a plain SHA-256 hash fine for gateway keys, when passwords need a slow hash?

## Step 6. More AIs and the Usage screen

**Problem.** Kids ask "how many coins did I spend?", and nobody has the answer.

**How we solved it.** The notebook from step 2 already has every order, so this screen only adds it up. Prices
live in one file with the date we checked them. If a price is missing, the screen says "Unknown". New AIs wait
in a list called `WAITING` until they have answered a real message, so the app never promises something we did
not see working.

**Read.** `app/prices.py`, `summary` in `app/usage.py`, then `WAITING` in `app/catalog.py`.

**Break it.** In `app/prices.json`, delete `gemini-3.5-flash-lite` and turn on "I pay for this key". The cost
becomes "Unknown" and not "$0".

**Interview questions**

16. Why show the median time to first word, and not the average?
17. The price of a model changes on 1 January. How does the app handle it?
18. What makes it easy to add another AI?

## Step 7. Hide private details

**Problem.** A kid writes their home address on the order slip, and the slip goes to a cook in another town.

**How we solved it.** Before a slip leaves the canteen, the helper covers private things with stickers such as
`[email 1]`. The same person always gets the same sticker, so the cook can still follow the story. The cook in
our own kitchen (Ollama) gets the real slip, because it never leaves. Patterns find the private parts, and we
measured how often they are right.

**Read.** `app/privacy/hide.py`, then `app/privacy/find.py`. Rewrite `tools/score.py` yourself!

**Break it.** In `find.py`, change `[6-9]` in `_MOBILE` to `\d` and run `python -m tools.check_privacy`. Recall
stays high and precision falls, because every long number is now a "phone".

**Interview questions**

19. What are precision and recall here? Which one matters more?
20. The score is 95% precision and 99% recall. Why should nobody trust that number too much?
21. What went wrong with the first version on very long text?

## Step 8. Reuse saved answers

**Problem.** Ten kids ask "what's for lunch?" and the cook makes the same answer ten times.

**How we solved it.** The helper looks in the notebook of old answers first. A small AI turns each question into
768 numbers, and similar questions get similar numbers. But "Flights from Chennai to Delhi" and "Flights from
Delhi to Chennai" are 0.998 alike! So the numbers only suggest, and a word check must also say yes: the same
important words in the same order. When in doubt, the helper asks the cook.

**Read.** `app/saved/same_question.py`, then `app/saved/answers.py`.

**Break it.** In `answers.py`, remove `same_question(...) and` and run `tests/test_saved_answers.py`. Order 13 now
gets the refund answer of order 12.

**Interview questions**

22. Why not just raise the similarity limit until there are no wrong answers?
23. The app finds only about half of the repeated questions. Why is that fine?
24. Why reuse only the first question of a chat?

## Step 9. The setup file

**Problem.** Our canteen works only in our own kitchen, because it needs our tools (Python, Node). Nobody else
can open one.

**How we solved it.** We pack the whole kitchen in one box. PyInstaller puts the app and its own small Python in
a folder. Inno Setup turns that folder into one file that installs it, makes a Start menu shortcut and can remove
it again. Chats and keys live outside the box, so a new box never throws them away.

**Read.** `installer/build.py`, `installer/setup.iss`, then `app/clean_up.py`.

**Break it.** In `app/clean_up.py`, replace the loop over file names with "delete the folder" and run
`tests/test_install.py`. The test puts a photo in that folder, and it is gone.

**Interview questions**

25. Why does the app install without an admin password?
26. The first build took some Windows files from a Java folder. Why is that a problem, and what was the fix?
27. Why does Windows warn people about this file, and what can be done?

## Steps 10 and 11. The release page, and honest numbers

**Problem.** "Our canteen is super fast!" is easy to say. Nobody believes it without a stopwatch.

**How we solved it.** A script is the stopwatch. It asks a pretend cook who answers at once, first directly and then
through the helper. The difference is the helper's own time. The README has only numbers from scripts, and says
who made the test and on which computer.

**Read.** `tools/measure.py`, then the table in `README.md`.

**Break it.** In `measure.py`, run all direct requests first and all gateway requests after them. If something else
on your computer gets busy halfway, the numbers become unfair. That is why we take turns.

**Interview questions**

28. Why measure with a pretend AI, and not with Gemini?
29. Why the middle value and p95, and not only the average?
30. How do you know that the app really opens in under 2 seconds for other people?

## Step 12. The server version for a team

**Problem.** The school is big now, and one helper is not enough. With two helpers, each has their own notebook, so a
kid can spend all their coins twice.

**How we solved it.** Both helpers use one coin board on the wall (Redis). "Is there room? Take it." is one single
move on that board, so two helpers can never take the same last coin. The big notebook (PostgreSQL) is shared too,
and a person at the door (nginx) sends each kid to a free helper. A helper who goes home first finishes the kids
who are already at the counter.

**Read.** `server/redis_limit.py`, then `server/main.py` and `compose.yaml`.

**Break it.** In `compose.yaml`, give gateway-2 its own Redis. Run `python -m tools.load_test_server`. The team can now
spend almost twice its limit, and the test says so.

**Interview questions**

31. The app uses a lock for `hold`. Why is that not enough for two copies?
32. One copy was stopped during the load test and no request failed. How?
33. Why does the server refuse everybody when Redis is down, but go on for a few seconds when PostgreSQL is down?

---

## Answers

1. The start of one answer and the end of another do not fit together. The reader would see one broken
   answer and not know it. We keep the first part, say it stopped and offer Retry.
2. It waits 60 seconds, and doubles that each time up to 15 minutes. This is called exponential backoff.
3. The request is the problem, not the AI. We tell the user, and suggest an AI that can read more.
4. `finally` runs on success, on errors and when the user presses Stop, so no request is ever missed.
5. Zero means "this was free". If we do not know, saying 0 would be a lie about money.
6. A test sends a secret word through the app, then searches the bytes of the database file for it.
7. Gemini reports a wrong key as 400 (we saw this in a real call), and OpenAI uses 429 for both "slow down"
   and "no credit left". So we read the error's type and words too.
8. Websites run inside the user's browser, and that browser is on the same computer. Origin stops a normal
   website. Host stops DNS rebinding, where a website's name is changed to point at 127.0.0.1.
9. The user finds out about a wrong key at once, on the screen where they can fix it, and not in the middle
   of a chat.
10. `react-markdown` builds React elements and never uses raw HTML, so it stays plain text. The page rules
    (Content-Security-Policy) also block any code that is not ours. Two locks are better than one.
11. The server sends one small JSON line for each piece. The browser reads them with a stream reader and draws
    at most once per frame, so fast answers do not make the window slow.
12. Loading a picture tells its owner that you opened it, and its address can carry words from your chat out.
13. With 20 requests at once, counting afterwards is too late: all 20 are already running and paid for.
14. "Is there room?" and "take the room" must happen as one step. Without the lock, two requests can both see
    the last free place and both take it. This is called a race condition.
15. People choose weak passwords that can be guessed, so guessing must be slow. Our keys are 32 random bytes,
    and nobody can guess those however fast they try.
16. One slow answer of 60 seconds pulls the average up a lot. The median is what usually happens.
17. Each price has a start date. We use the last one that has started, so old rows keep their old cost.
18. Every AI has the same small shape (`stream` and `models`). Most use the OpenAI format, so a new one is only
    an address and a few words of help. The router does not change.
19. Precision: of what we hid, how much was really private. Recall: of what was private, how much we hid. Recall
    matters more here: a missed key can leak, but a hidden order number is only annoying.
20. The same author wrote the rules and the 123 test lines, so the lines may miss what real people type. A fair
    test needs lines from other people. The rules were not changed after the first score.
21. One pattern tried every start and every length, so the time grew with the square of the text. A 100,000
    letter paste froze the app. We capped the lengths, and a test now fails if any strange text is slow.
22. The wrong pairs can score higher than the right ones (0.998 for the flights). At 0.95, 5 of 33 wrong answers
    were still reused in the second half of our pairs, and only 14 of 27 good ones. No limit separates them.
23. The two mistakes do not cost the same. Missing a repeat costs a few seconds. A wrong answer costs trust. The
    script found 0 wrong of 67, on pairs that we wrote ourselves, so real users may still find one.
24. A later question like "why?" depends on what was said before, so the same words can need another answer.
25. It installs only for the current user, inside that user's own folder. Only shared places need an admin.
26. The same code would give a different file on each computer, and the wrong file version can crash. The build
    now gives PyInstaller a PATH with only the Windows folders.
27. The file is not signed and is new, so Windows has no reason to trust it yet. Signing helps. Until then we
    publish the SHA-256, so people can check that they have the same file that we made.
28. Gemini's own time changes by hundreds of milliseconds, which would hide our 6 ms. The pretend AI is always the
    same, so the difference is ours. It is only in the tool, never in the app.
29. The middle value is what usually happens. p95 shows the slow cases: 95 of 100 requests are faster than it.
30. We don't. It is one laptop, and the first start after installing took about 10 seconds, while Windows checked
    the new files. The README says both.
31. A lock lives inside one program. The other copy can't see it. A script in Redis runs alone from start to end,
    so it does the same job for all copies.
32. The stopped copy takes no new requests and has up to 60 seconds to finish the open ones. nginx can't connect to
    it any more, so it uses the other copy. A crash is different: the 13 requests inside that copy were lost.
33. Without Redis we can't check the limit, and passing it can cost real money. Without PostgreSQL, at first
    only the usage rows are late. They wait in memory and are written when it is back.
    Each copy remembers a team key for 10 seconds. After that it can't check keys, so it refuses everybody too.
