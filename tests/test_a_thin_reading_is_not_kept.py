"""A thin reading does not replace a whole one.

The classroom is read live, and the reading is not always whole: the
cards sometimes come back empty, and the coursework and the stream
sometimes come back with half of what they held last time.  Such a
reading was written over the copy that held everything, so the copy
held nothing -- and the answer to "what do I need to include in the
assignment" was built on a classroom with one post and no words in it.

So a reading is weighed, and a reading that weighs less than the copy
already kept is not kept.
"""

from __future__ import annotations

import unittest

from campus_pu.personal import _reading_weight


def a_course(
    name: str = "263 CSE403.17 Internet and Web Technologies",
    assignments: int = 2,
    posts: int = 8,
    words: int = 200,
    course_id: str = "one",
) -> dict:
    """One course of a classroom reading."""

    return {
        "id": course_id,
        "name": name,
        "assignments": [{"title": f"work {number}"} for number in range(assignments)],
        "posts": [
            {"title": f"post {number}", "text": "x" * words} for number in range(posts)
        ],
    }


def a_reading(*courses: dict) -> dict:
    """A classroom reading."""

    return {"courses": list(courses)}


class TestTheWeightOfAReading(unittest.TestCase):
    """A reading is weighed by what it holds."""

    def test_an_empty_reading_holds_nothing(self):
        self.assertEqual(_reading_weight({}), 0)
        self.assertEqual(_reading_weight(None), 0)
        self.assertEqual(_reading_weight(a_reading()), 0)

    def test_a_whole_reading_holds_more_than_a_thin_one(self):
        whole = _reading_weight(a_reading(a_course()))
        thin = _reading_weight(
            a_reading(a_course(assignments=1, posts=1, words=0))
        )
        self.assertGreater(whole, thin)

    def test_the_courses_count(self):
        one = _reading_weight(a_reading(a_course(posts=0, assignments=0)))
        two = _reading_weight(a_reading(a_course(posts=0, assignments=0), a_course(posts=0, assignments=0)))
        self.assertGreater(two, one)

    def test_the_words_of_the_posts_count(self):
        said = _reading_weight(a_reading(a_course(words=2000)))
        barely = _reading_weight(a_reading(a_course(words=10)))
        self.assertGreater(said, barely)


class TestTheThinReadingIsRefused(unittest.TestCase):
    """A reading that holds less is not kept."""

    def setUp(self) -> None:
        from campus_pu.personal import PersonalResolver

        self.resolver = object.__new__(PersonalResolver)
        self.whole = a_reading(a_course())
        self.thin = a_reading(a_course(assignments=1, posts=1, words=0))
        self.nothing = a_reading()

    def test_a_thin_reading_is_thinner(self):
        self.assertTrue(self.resolver._reading_is_thinner(self.thin, self.whole))

    def test_a_reading_with_nothing_in_it_is_thinner(self):
        self.assertTrue(self.resolver._reading_is_thinner(self.nothing, self.whole))

    def test_a_whole_reading_is_not_thinner(self):
        self.assertFalse(self.resolver._reading_is_thinner(self.whole, self.thin))

    def test_a_reading_of_the_same_size_is_not_thinner(self):
        self.assertFalse(self.resolver._reading_is_thinner(self.whole, self.whole))

    def test_nothing_kept_means_nothing_is_thinner(self):
        # There is nothing to protect, so any reading is welcome.
        self.assertFalse(self.resolver._reading_is_thinner(self.nothing, None))
        self.assertFalse(self.resolver._reading_is_thinner(self.nothing, a_reading()))


class TestTheCoursesAreComparedOneByOne(unittest.TestCase):
    """A question that names a course reads that course and no other."""

    def setUp(self) -> None:
        from campus_pu.personal import PersonalResolver

        self.resolver = object.__new__(PersonalResolver)

    def _course(self, course_id: str, **kwargs) -> dict:
        course = a_course(course_id=course_id, **kwargs)
        return course

    def test_a_narrower_reading_is_not_thinner(self):
        # The kept copy holds two courses; the live reading holds one of
        # them, because the question named that one.  That is a narrower
        # reading, and it is the newer truth.
        kept = a_reading(self._course("one"), self._course("two"))
        fresh = a_reading(self._course("one"))
        self.assertFalse(self.resolver._reading_is_thinner(fresh, kept))

    def test_a_course_that_holds_less_is_thinner(self):
        kept = a_reading(self._course("one"))
        fresh = a_reading(self._course("one", assignments=1, posts=1, words=0))
        self.assertTrue(self.resolver._reading_is_thinner(fresh, kept))

    def test_a_course_that_was_not_read_is_not_thinner(self):
        # The reading says it did not read the other course, so nothing
        # was lost by it.
        kept = a_reading(self._course("one"), self._course("two"))
        skipped = self._course("two")
        skipped["skipped"] = "not read: the question named another course"
        fresh = a_reading(self._course("one"), skipped)
        self.assertFalse(self.resolver._reading_is_thinner(fresh, kept))

    def test_a_reading_of_nothing_at_all_is_thinner(self):
        kept = a_reading(self._course("one"))
        fresh = a_reading()
        self.assertTrue(self.resolver._reading_is_thinner(fresh, kept))


if __name__ == "__main__":
    unittest.main()
