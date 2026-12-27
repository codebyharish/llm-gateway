"""PRACTICE: Harish will delete this and write it again.

Precision: of everything we hid, how much was really private?
Recall:    of everything private, how much did we hide?
"""


def precision_recall(found: set, truth: set) -> tuple[float, float]:
    right = len(found & truth)
    precision = right / len(found) if found else 1.0  # we hid nothing, so nothing was hidden by mistake
    recall = right / len(truth) if truth else 1.0  # there was nothing to find, so we missed nothing
    return precision, recall
