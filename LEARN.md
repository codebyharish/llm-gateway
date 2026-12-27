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

---

## Answers

1. The start of one answer and the end of another do not fit together. The reader would see one broken
   answer and not know it. We keep the first part, say it stopped and offer Retry.
2. It waits 60 seconds, and doubles that each time up to 15 minutes. This is called exponential backoff.
3. The request is the problem, not the AI. We tell the user, and suggest an AI that can read more.
4. `finally` runs on success, on errors and when the user presses Stop, so no request is ever missed.
5. Zero means "this was free". If we do not know, saying 0 would be a lie about money.
6. A test sends a secret word through the app, then searches the bytes of the database file for it.
