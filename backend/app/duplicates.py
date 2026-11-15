"""Is this course already in the catalogue?

Two answers:
  exact    the same code once spelling is ignored (CSC499 = csc-499 = "CSC 499").
           Never allowed; the database enforces it too (uq_course_code_key).
  similar  probably the same course under another spelling: a nearly identical
           name (numbers in it must agree: "Calculus I" is not "Calculus II"), or the same number with a similar letter prefix (CS499 / CSC499).
           A warning the person can overrule.

Neighbouring numbers (CSC498 / CSC499) are not similar: that is how course
codes normally look, and it would warn on every course.
"""

import re
from difflib import SequenceMatcher

from app.extensions import db
from app.models import Course

NAME_ALIKE = 0.85       # "Capstone Project" / "Capstone Projct"
PREFIX_ALIKE = 0.6      # CS / CSC yes, CS / CE no
_ROMAN = {"i", "ii", "iii", "iv", "v", "vi"}


def code_key(code):
    """Must match the expression of the uq_course_code_key index."""
    return re.sub(r"[^A-Za-z0-9]", "", str(code)).upper()


def _name_key(name):
    """(words, numbers): "Calculus II (Lab)" -> ("calculus lab", ("ii",))."""
    tokens = re.sub(r"[^a-z0-9]+", " ", str(name).lower()).split()
    numbers = tuple(t for t in tokens if t in _ROMAN or any(ch.isdigit() for ch in t))
    return " ".join(t for t in tokens if t not in numbers), numbers


def _alike(a, b):
    return SequenceMatcher(None, a, b).ratio()


def _split(key):
    """CSC499 -> ("CSC", "499")."""
    return re.match(r"([A-Z]*)(.*)", key).groups()


def find(code, name, exclude_id=None):
    """(the course with the same code or None, similar courses)."""
    key = code_key(code)
    words, numbers = _name_key(name)
    letters, number = _split(key)
    exact, similar = None, []
    for c in db.session.query(Course).order_by(Course.code).all():
        if c.id == exclude_id:
            continue
        other = code_key(c.code)
        if key and other == key:
            exact = c
            continue
        other_letters, other_number = _split(other)
        same_number = (number and number == other_number
                       and _alike(letters, other_letters) > PREFIX_ALIKE)
        # "Calculus I" and "Calculus II" are different courses: numbers must agree.
        other_words, other_numbers = _name_key(c.name)
        same_name = (words and numbers == other_numbers
                     and _alike(words, other_words) >= NAME_ALIKE)
        if same_number or same_name:
            similar.append(c)
    return exact, similar
