"""Every sentence the gateway says to a person. Simple English, and always what to do next."""

from app.errors import Reason

_WHY = {
    Reason.LIMIT: "{name}'s limit is over",
    Reason.CREDIT: "{name} is out of credit",
    Reason.DOWN: "{name} is not working right now",
    Reason.NETWORK: "{name} could not be reached",
    Reason.TIMEOUT: "{name} took too long",
    Reason.KEY: "{name}'s key was refused",
    Reason.MODEL: "{name}'s model is not available",
    Reason.EMPTY: "{name} gave an empty answer",
    Reason.PAUSED: "{name} is paused",
}


def why(name: str, reason: Reason) -> str:
    return _WHY[reason].format(name=name)


def reason_alone(reason: str) -> str:
    """A few words for the usage table, where the AI's name is already beside it."""
    return {
        Reason.LIMIT: "Limit is over",
        Reason.CREDIT: "Out of credit",
        Reason.DOWN: "Not working",
        Reason.NETWORK: "Could not be reached",
        Reason.TIMEOUT: "Took too long",
        Reason.KEY: "Key refused",
        Reason.MODEL: "Model not available",
        Reason.EMPTY: "Empty answer",
        Reason.PAUSED: "All paused",
        Reason.TOO_LONG: "Chat too long",
        Reason.OWN_LIMIT: "Your own limit",
        Reason.BAD_REQUEST: "Message not accepted",
    }[Reason(reason)]


def _inside(sentence_part: str) -> str:
    """ "This computer" is a name, but in the middle of a sentence it needs a small t."""
    return sentence_part.replace("This computer", "this computer", 1)


def _join(parts: list[str]) -> str:
    parts = parts[:1] + [_inside(p) for p in parts[1:]]
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def switched(skipped: list[tuple[str, Reason]], answered_by: str) -> str:
    return f"{_join([why(n, r) for n, r in skipped])}, so {_inside(answered_by)} answered."


def wait_time(seconds: float) -> str:
    if seconds < 60:
        n, unit = max(1, round(seconds)), "second"
    elif seconds < 3600:
        n, unit = -(-int(seconds) // 60), "minute"
    else:
        n, unit = -(-int(seconds) // 3600), "hour"
    return f"{n} {unit}" + ("" if n == 1 else "s")


def nobody_answered(
    skipped: list[tuple[str, Reason]], back_first: tuple[str, float] | None
) -> str:
    if not skipped:
        return "You have not added an AI yet. Open My AIs and add one."
    reasons = {r for _, r in skipped}
    if reasons == {Reason.PAUSED}:
        return "All your AIs are paused. Open My AIs and turn one on."
    if Reason.NETWORK in reasons and reasons <= {Reason.NETWORK, Reason.PAUSED}:
        return "There is no internet connection. Check your Wi-Fi, then press Retry."
    text = _join([why(n, r) for n, r in skipped]) + "."
    if back_first:
        name, seconds = back_first
        return f"{text} {name} is back first, in {wait_time(seconds)}."
    if Reason.KEY in reasons:
        return f"{text} Open My AIs and check the key."
    if Reason.MODEL in reasons:
        return f"{text} Open My AIs and choose another model."
    if Reason.CREDIT in reasons:
        return f"{text} Add another AI in My AIs, or add credit on its website."
    return f"{text} Press Retry in a moment."


def too_long(name: str, longer: str | None) -> str:
    text = f"This chat is too long for {_inside(name)}."
    if longer:
        return f"{text} {longer} accepts longer messages."
    return f"{text} Start a new chat, or send a shorter message."


def own_limit(app: str, seconds: float) -> str:
    return (
        f"{app} reached the tokens-per-minute limit you gave it. There is room again in "
        f"{wait_time(seconds)}. You can raise the limit in Connect other apps."
    )


OWN_LIMIT_TOO_SMALL = (
    "This message alone is bigger than the tokens-per-minute limit of this app. "
    "Raise the limit in Connect other apps, or send less text."
)
DAILY_LIMIT = "Your daily limit is used up. You can raise it in Settings, or wait until tomorrow."
BAD_REQUEST = "{name} could not read this message. Change it a little and send it again."
STOPPED_EARLY = "{name} stopped before finishing. This is only part of the answer."
CUT_SHORT = "The answer reached the length limit of {name}. Ask it to continue."
