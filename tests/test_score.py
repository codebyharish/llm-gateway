from tools.score import precision_recall


def test_all_right():
    assert precision_recall({1, 2}, {1, 2}) == (1.0, 1.0)


def test_one_missed():
    assert precision_recall({1}, {1, 2}) == (1.0, 0.5)


def test_one_hidden_by_mistake():
    assert precision_recall({1, 2, 3, 4}, {1, 2, 3}) == (0.75, 1.0)


def test_both_kinds_of_mistake():
    assert precision_recall({1, 2, 3, 4}, {1, 2, 5, 6, 7}) == (0.5, 0.4)


def test_nothing_found_and_nothing_there():
    assert precision_recall(set(), {1}) == (1.0, 0.0)
    assert precision_recall({1}, set()) == (0.0, 1.0)
    assert precision_recall(set(), set()) == (1.0, 1.0)
