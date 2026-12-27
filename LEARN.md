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
