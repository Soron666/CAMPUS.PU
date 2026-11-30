"""Does the post reader read the posts the way the page shows them?

The shapes are the ones the live page was measured with: an
announcement, a material, an assignment and the page's own furniture.
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")))

from campus_pu.integrations import google_pages

ANNOUNCEMENT = {
    "text": "Post by Sheikh Hasanul Banna Sheikh Hasanul Banna Created 12:01 PM 12:01 PM more_vert More options CSE437 Final Exam Syllabus and Suggestions: Total 5 Questions. Answer any 4. Each question has two parts (a, b). Total Marks 30.",
    "body": "CSE437 Final Exam Syllabus and Suggestions:\nTotal 5 Questions. Answer any 4.\nEach question has two parts (a, b).\nTotal Marks 30.",
    "heading": "Post by Sheikh Hasanul Banna",
    "when": "12:01 PM",
    "title": "",
    "kind": "",
}

ANNOUNCEMENT_WITH_TITLE = {
    "text": "Post by Sheikh Hasanul Banna Sheikh Hasanul Banna Created Oct 5 Oct 5 more_vert More options Class Test 1 Date and Time: 9 October 2026, class time. Room: 701",
    "body": "Class Test 1 Date and Time: 9 October 2026, class time. Room: 701 2 questions, 5 marks each.",
    "heading": "Post by Sheikh Hasanul Banna",
    "when": "Oct 5",
    "title": "Class Test 1",
    "kind": "",
}

MATERIAL = {
    "text": "book Material: \"Class recording from 22 November 2026\" Sheikh Hasanul Banna posted a new material: Class recording from 22 November 2026 Created Nov 22 Nov 22",
    "body": "Material: \"Class recording from 22 November 2026\" Sheikh Hasanul Banna posted a new material: Class recording from 22 November 2026 Created Nov 22 Nov 22",
    "heading": "Material: \"Class recording from 22 November 2026\"",
    "when": "Nov 22",
    "title": "",
    "kind": "",
}

ASSIGNMENT = {
    "text": "Assignment: \"Assignment 2- Decision and Loop\" Abdullah Mohammed Amimul Ehsan posted a new assignment: Assignment 2- Decision and Loop Created Aug 7 Aug 7",
    "body": "Assignment: \"Assignment 2- Decision and Loop\" Abdullah Mohammed Amimul Ehsan posted a new assignment: Assignment 2- Decision and Loop Created Aug 7 Aug 7",
    "heading": "Assignment: \"Assignment 2- Decision and Loop\"",
    "when": "Aug 7",
    "title": "",
    "kind": "",
}

NOISE = {
    "text": "more_vert More options",
    "body": "More options",
    "heading": "",
    "when": "",
    "title": "",
    "kind": "",
}

COMMENTS = {
    "text": "Add comment Add comment",
    "body": "No class comments",
    "heading": "No class comments",
    "when": "",
    "title": "",
    "kind": "",
}

for name, shape in (
    ("announcement", ANNOUNCEMENT),
    ("announcement with a title", ANNOUNCEMENT_WITH_TITLE),
    ("material", MATERIAL),
    ("assignment", ASSIGNMENT),
    ("the options button", NOISE),
    ("the comment box", COMMENTS),
):
    post = google_pages._post(shape)
    print("--", name)
    if post is None:
        print("   (not a post)")
        continue
    for key in ("kind", "title", "author", "date"):
        print("   %-7s %s" % (key, post[key]))
    print("   text    %s" % post["text"].replace("\n", " | "))
