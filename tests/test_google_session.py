"""Google, with an address and a password.

Every test here is **offline**.  The opener is a fake one, so a test
can never reach Google; a test that would have reached Google is a
test that could not be trusted to be repeatable.
"""

from __future__ import annotations

import http.cookiejar
import json
import unittest
import urllib.error

from campus_pu.integrations import google_session as session_api


class FakeCookie:
    """A cookie, without the parts of a cookie that do not matter here."""

    def __init__(self, name: str, value: str, domain: str = "accounts.google.com") -> None:
        self.name = name
        self.value = value
        self.domain = domain
        self.path = "/"
        self.expires = None
        self.secure = False

    def get_nonstandard_attr(self, key: str, default=None):
        return default


class FakeResponse:
    """What an opener gives back."""

    def __init__(self, body: str, url: str) -> None:
        self._body = body.encode("utf-8")
        self._url = url

    def read(self) -> bytes:
        return self._body

    def geturl(self) -> str:
        return self._url

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args) -> bool:
        return False


class FakeOpener:
    """An opener that answers with the pages it was given."""

    def __init__(self, pages, cookies=None, error=None) -> None:
        self.pages = list(pages)
        self.cookies = cookies or []
        self.error = error
        self.requests = []

    def open(self, request, timeout=None):
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        body, url = self.pages.pop(0)
        for cookie in self.cookies:
            request.add_unredirected_header("Cookie", "")
        return FakeResponse(body, url)


class SigningIn(unittest.TestCase):
    """Every way a sign-in can be refused is told apart."""

    FORM = (
        "<html><form action='https://accounts.google.com/ServiceLogin'>"
        "<input type='hidden' name='continue' value='https://www.google.com/'>"
        "<input type='hidden' name='service' value='ah'>"
        "<input name='Email' type='email'>"
        "<input name='Passwd' type='password'>"
        "</form></html>"
    )

    def _sign_in(self, second_body, second_url="https://myaccount.google.com/", cookies=None):
        opener = FakeOpener(
            [(self.FORM, "https://accounts.google.com/ServiceLogin")],
            cookies=cookies,
        )
        opener.pages.append((second_body, second_url))
        jar = []
        opener.cookies = cookies or []
        # The fake opener puts the cookies in the jar on the second call,
        # which is when Google would have signed the student in.
        original_open = opener.open

        def open_with_cookies(request, timeout=None):
            response = original_open(request, timeout=timeout)
            if len(opener.requests) > 1:
                jar.extend(FakeCookie(name, value) for name, value in opener.cookies)
            return response

        opener.open = open_with_cookies
        return session_api.sign_in(
            "student@example.com", "secret", opener=opener, jar=jar
        )

    def test_a_wrong_password_is_told_apart(self):
        with self.assertRaises(session_api.GoogleAuthError) as caught:
            self._sign_in("<html><input name='Passwd' type='password'></html>")
        self.assertEqual(caught.exception.reason, "wrong_password")
        self.assertNotIn("secret", str(caught.exception))

    def test_a_captcha_is_told_apart(self):
        with self.assertRaises(session_api.GoogleAuthError) as caught:
            self._sign_in("<html>Our systems have detected unusual traffic</html>")
        self.assertEqual(caught.exception.reason, "captcha")

    def test_a_captcha_redirect_is_told_apart(self):
        with self.assertRaises(session_api.GoogleAuthError) as caught:
            self._sign_in(
                "<html></html>", second_url="https://accounts.google.com/sorry/index"
            )
        self.assertEqual(caught.exception.reason, "captcha")

    def test_a_second_factor_is_told_apart(self):
        with self.assertRaises(session_api.GoogleAuthError) as caught:
            self._sign_in(
                "<html>2-Step Verification</html>",
                second_url="https://accounts.google.com/signin/challenge/secondfactor",
            )
        self.assertEqual(caught.exception.reason, "two_factor")

    def test_a_refusal_is_told_apart(self):
        opener = FakeOpener([], error=urllib.error.HTTPError(
            "https://accounts.google.com/ServiceLogin", 403, "Forbidden", None, None
        ))
        with self.assertRaises(session_api.GoogleAuthError) as caught:
            session_api.sign_in(
                "student@example.com", "secret", opener=opener, jar=[]
            )
        self.assertEqual(caught.exception.reason, "blocked")

    def test_a_network_failure_is_told_apart(self):
        opener = FakeOpener([], error=urllib.error.URLError("no route"))
        with self.assertRaises(session_api.GoogleAuthError) as caught:
            session_api.sign_in(
                "student@example.com", "secret", opener=opener, jar=[]
            )
        self.assertEqual(caught.exception.reason, "unreachable")

    def test_a_successful_sign_in_gives_a_session(self):
        session = self._sign_in(
            "<html>Welcome</html>", cookies=[("SID", "a-session"), ("SSID", "b-session")]
        )
        self.assertTrue(session.signed_in)
        self.assertEqual(session.email, "student@example.com")
        self.assertTrue(session.has_auth_cookie())

    def test_the_password_is_never_kept(self):
        session = self._sign_in(
            "<html>Welcome</html>", cookies=[("SID", "a-session")]
        )
        self.assertNotIn("secret", json.dumps(session.to_dict()))

    def test_an_empty_address_or_password_is_refused(self):
        with self.assertRaises(session_api.GoogleAuthError):
            session_api.sign_in("", "secret")
        with self.assertRaises(session_api.GoogleAuthError):
            session_api.sign_in("student@example.com", "")


class TheSession(unittest.TestCase):
    """A session survives being written down and read back."""

    def test_it_round_trips(self):
        session = session_api.GoogleSession(
            email="student@example.com",
            cookies=[{"name": "SID", "value": "x", "domain": ".google.com"}],
            signed_in=True,
        )
        again = session_api.GoogleSession.from_dict(session.to_dict())
        self.assertEqual(again.email, "student@example.com")
        self.assertTrue(again.signed_in)
        self.assertEqual(again.cookies[0]["name"], "SID")

    def test_the_cookie_header_is_built_for_the_host(self):
        session = session_api.GoogleSession(
            email="a@b.c",
            cookies=[
                {"name": "SID", "value": "x", "domain": ".google.com"},
                {"name": "OTHER", "value": "y", "domain": ".example.org"},
            ],
        )
        header = session.cookie_header("accounts.google.com")
        self.assertIn("SID=x", header)
        self.assertNotIn("OTHER", header)

    def test_no_host_means_every_cookie(self):
        session = session_api.GoogleSession(
            email="a@b.c",
            cookies=[{"name": "A", "value": "1"}, {"name": "B", "value": "2"}],
        )
        self.assertIn("A=1", session.cookie_header())
        self.assertIn("B=2", session.cookie_header())

    def test_signing_out_throws_it_away(self):
        session = session_api.GoogleSession(
            email="a@b.c", cookies=[{"name": "SID", "value": "x"}], signed_in=True
        )
        session_api.sign_out(session)
        self.assertFalse(session.signed_in)
        self.assertEqual(session.cookies, [])
        self.assertFalse(session_api.is_signed_in(session))


def page(data) -> str:
    """A page with the data Google puts inside it."""

    return (
        "<html><head><script>window['_DR_initial_'] = "
        + json.dumps(data)
        + ";</script></head><body></body></html>"
    )


class ReadingTheClassroom(unittest.TestCase):
    """The student's own classrooms are read out of their own page."""

    def test_the_courses_are_found(self):
        body = page(
            {
                "c": [
                    {
                        "id": "c1",
                        "name": "CSE401 Software Engineering",
                        "section": "A",
                        "teacherFolder": {"title": "Dr Someone"},
                        "alternateLink": "https://classroom.google.com/c/c1",
                    }
                ]
            }
        )
        opener = FakeOpener([(body, "https://classroom.google.com/")])
        session = session_api.GoogleSession(email="a@b.c", signed_in=True)
        courses = session_api.classroom_courses(session, opener=opener)
        self.assertEqual(len(courses), 1)
        self.assertEqual(courses[0]["name"], "CSE401 Software Engineering")
        self.assertEqual(courses[0]["section"], "A")
        self.assertEqual(courses[0]["teacher"], "Dr Someone")

    def test_a_page_with_no_data_is_an_error_not_an_empty_list(self):
        opener = FakeOpener([("<html>nothing here</html>", "https://classroom.google.com/")])
        session = session_api.GoogleSession(email="a@b.c", signed_in=True)
        with self.assertRaises(Exception):
            session_api.classroom_courses(session, opener=opener)

    def test_the_coursework_is_found(self):
        body = page(
            {
                "w": [
                    {
                        "id": "w1",
                        "title": "Assignment 1",
                        "workType": "ASSIGNMENT",
                        "state": "PUBLISHED",
                        "due": {"date": "2026-12-18"},
                        "maxPoints": 20,
                        "alternateLink": "https://classroom.google.com/c/c1/a/w1",
                    }
                ]
            }
        )
        opener = FakeOpener([(body, "https://classroom.google.com/c/c1")])
        session = session_api.GoogleSession(email="a@b.c", signed_in=True)
        work = session_api.classroom_coursework(session, "c1", opener=opener)
        self.assertEqual(len(work), 1)
        self.assertEqual(work[0]["title"], "Assignment 1")
        self.assertEqual(work[0]["due"], "2026-12-18")
        self.assertEqual(work[0]["max_points"], 20)

    def test_the_submissions_are_found(self):
        body = page(
            {
                "s": [
                    {
                        "state": "TURNED_IN",
                        "assignedGrade": {"value": 18},
                        "courseWork": {"title": "Assignment 1"},
                    }
                ]
            }
        )
        opener = FakeOpener([(body, "https://classroom.google.com/c/c1")])
        session = session_api.GoogleSession(email="a@b.c", signed_in=True)
        submissions = session_api.classroom_submissions(session, "c1", opener=opener)
        self.assertEqual(len(submissions), 1)
        self.assertEqual(submissions[0]["assigned"], 18)
        self.assertEqual(submissions[0]["state"], "TURNED_IN")


class ReadingTheCalendar(unittest.TestCase):
    """The next events are read out of the student's own calendar."""

    def test_the_events_are_found(self):
        body = page(
            {
                "e": [
                    {
                        "summary": "CSE401 lecture",
                        "start": {"dateTime": "2026-12-18T10:00:00+06:00"},
                        "location": "Room 3",
                        "conferenceData": {
                            "entryPoints": [
                                {"entryPointType": "video", "uri": "https://meet.google.com/abc"}
                            ]
                        },
                        "htmlLink": "https://calendar.google.com/event?eid=1",
                    }
                ]
            }
        )
        opener = FakeOpener([(body, "https://calendar.google.com/")])
        session = session_api.GoogleSession(email="a@b.c", signed_in=True)
        events = session_api.calendar_events(session, opener=opener)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["title"], "CSE401 lecture")
        self.assertEqual(events[0]["meet_link"], "https://meet.google.com/abc")
        self.assertEqual(events[0]["location"], "Room 3")

    def test_the_number_of_events_is_capped(self):
        body = page(
            {
                "e": [
                    {
                        "summary": f"Event {index}",
                        "start": {"dateTime": "2026-12-18T10:00:00+06:00"},
                    }
                    for index in range(20)
                ]
            }
        )
        opener = FakeOpener([(body, "https://calendar.google.com/")])
        session = session_api.GoogleSession(email="a@b.c", signed_in=True)
        events = session_api.calendar_events(session, max_results=3, opener=opener)
        self.assertEqual(len(events), 3)


class TheBootstrap(unittest.TestCase):
    """The data is found whichever way the page spells it."""

    def test_the_usual_shape(self):
        found = session_api._bootstrap_json(page({"a": 1}))
        self.assertEqual(found, {"a": 1})

    def test_the_other_shape(self):
        body = "<script>window._DR_ = {\"a\": 1};</script>"
        self.assertEqual(session_api._bootstrap_json(body), {"a": 1})

    def test_a_brace_inside_a_string_does_not_end_it(self):
        body = page({"a": "}; not the end {"})
        found = session_api._bootstrap_json(body)
        self.assertEqual(found, {"a": "}; not the end {"})

    def test_a_page_with_no_data(self):
        self.assertIsNone(session_api._bootstrap_json("<html></html>"))


if __name__ == "__main__":
    unittest.main()
