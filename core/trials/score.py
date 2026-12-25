"""How a paper was read: right, missed with a warning, or silently wrong."""

from mateen.model import InputError
from mateen.intake import read_questions


def read(path, names=("Midterm exam", "Final exam"), codes=("1.1", "2.1")):
    try:
        return read_questions(path, list(names), list(codes))
    except InputError as e:
        return e.problems


def judge(found, key) -> tuple[int, list[str], list[str]]:
    """(right, misses that carry a warning, silent misses)"""
    if found and isinstance(found[0], str):
        return 0, [w for _, w in key], []
    right, warned, silent, used = 0, [], [], set()
    noted = any("not found before" in q.note for q in found)
    for marks, words in key:
        own = [n for n, q in enumerate(found) if any(w in q.text for w in words.split("|"))]
        q = found[own[0]] if len(own) == 1 else None
        used |= set(own)
        alone = q and sum(any(w in q.text for w in words2.split("|")) for _, words2 in key) == 1
        if marks is None:  # the paper is wrong or unclear: right is to say so
            right += any(found[n].note for n in own)
            if not any(found[n].note for n in own):
                silent.append(f"{words}: no warning, got {[(found[n].label, found[n].marks) for n in own]}")
        elif alone and str(q.marks) == marks:
            right += 1
        elif (any(found[n].note for n in own) if own else noted):
            warned.append(f"{words}: {[(found[n].marks, found[n].note) for n in own]}")
        else:
            silent.append(f"{words}: wanted {marks}, got {[(found[n].label, found[n].marks) for n in own]}")
    silent += [f"extra: {q.label} {q.marks} {q.text[:40]}" for n, q in enumerate(found) if n not in used and not q.note]
    return right, warned, silent
