"""Build the CAMPUS.PU benchmark.

The questions here are written against the frozen corpus.  Each answerable
question names the facts a correct answer must contain, and where a fact
lives in a single document, that document.  Each unanswerable question is
a plausible student question that the corpus does not cover -- the point
of the unanswerable half is that a system which answers them is
hallucinating.

Running this script rewrites ``benchmark/questions.json``.

    python scripts/build_benchmark.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# The default Windows console is cp1252 and cannot represent Bangla,
# which the benchmark contains.  Reconfigure once, here, rather than
# sprinkling errors="ignore" through the code.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from campus_pu.eval.benchmark import BenchmarkQuestion, save_benchmark  # noqa: E402

# Short aliases for the document titles, so the question table below stays
# readable.
CSE = "Department of Computer Science & Engineering"
CSE_CURR = "Curriculum - Department of Computer Science & Engineering"
CSE_PROG = "Programs Offering - Department of Computer Science & Engineering"
CSE_RES = "Research - Department of Computer Science & Engineering"
CSE_NOTICE = "Notice & Events - Department of Computer Science & Engineering"
CSE_MOU = "MOU Partners - Department of Computer Science & Engineering"
CSE_ALUMNI = "Alumni - Department of Computer Science & Engineering"
ALL_PROG = "All Programs"
LIBRARY = "Modern Library"
LIB_OFFICE = "Office of the Library"
LAB = "computer-lab"
MEDICAL = "Medical Center"
SPORTS = "Sports complex"
CAFETERIA = "Cafeteria"
TRANSPORT = "Transport Service"
CONTACT = "Contact Us"
REGISTRAR = "Office of the Registrar"
EXAMS = "Controller of Examinations"
PROCTOR = "Proctorial Body"
STUDENT_AFFAIRS = "Student Affairs"
ADMISSION_TEAM = "Admission & Promotion Team"
ADMIN = "Administration"
VALUES = "Core Values"
VISION = "Vision & Mission"
HISTORY = "History & Heritage"
ACCREDIT = "Accreditation"
WHY = "Why Study With Us"
CLUBS = "PU Programming Club"
NOTICES = "Notices & Events"
CAREERS = "Careers"
DEANS = "Dean of Faculties"
BOT = "Board of Trustees"
SYNDICATE = "Syndicate"
CHANCELLOR = "Chancellor"
VC = "Vice Chancellor"
POLICIES = "University Policies"
ADMISSIONS = "Admissions"
UGC = "UGC Compliance"
TRANSPORT_FACILITY = "Transport Facility"
DISCLOSURE = "Disclosure"
PU_MAIN = "Presidency University | UGC Approved Private University in Dhaka"
PU_CAMPUS = "Presidency University: Campus, Faculties, Admission and CSE Faculty"
ADMIN_LOG = "Admin & Logistics"
HRM = "Human Resource Management (HRM)"

# (id, question, category, language, keywords, documents)
ANSWERABLE: list[tuple] = [
    # ---- the CSE department itself -------------------------------------
    ("A001", "How many faculty members does the CSE department have?", "faculty", "en",
     ["21"], [CSE]),
    ("A002", "What does the CSE department say it is committed to?", "academics", "en",
     ["academic excellence", "innovators"], [CSE]),
    ("A003", "When was the CSE department established?", "academics", "en",
     ["2003"], [CSE]),
    ("A004", "Who is the Chairman of the Department of CSE?", "faculty", "en",
     ["Mir Mohammad Azad"], [CSE, CSE_RES, CSE_PROG]),
    ("A005", "What is the name of the Dean of the School of Engineering who also chairs the CSE department?",
     "faculty", "en", ["Mir Mohammad Azad"], [CSE, DEANS]),
    ("A006", "Which professor leads the CSE department's Artificial Intelligence and Machine Learning research?",
     "faculty", "en", ["Mir Mohammad Azad"], [CSE_RES]),
    ("A007", "Name a professor listed in the CSE faculty list besides the chairman.", "faculty", "en",
     ["Shahidul Islam Khan"], [CSE_PROG, CSE_RES]),
    ("A008", "Name an associate professor listed in the CSE faculty list.", "faculty", "en",
     ["Kakali Chowdhury"], [CSE_PROG, CSE_RES]),
    ("A009", "Who is listed as the Assistant Professor and Coordinator in the CSE department?",
     "faculty", "en", ["Minhazul Alam"], [CSE_PROG, CSE_RES]),
    ("A010", "Which CSE faculty member teaches mathematics as a lecturer?", "faculty", "en",
     ["Avoy Roy"], [CSE_PROG, CSE_RES]),
    ("A011", "What research areas does the CSE department list?", "academics", "en",
     ["Artificial Intelligence", "Cybersecurity", "Software Engineering"], [CSE_RES]),
    ("A012", "What does the CSE department say about cybersecurity research?", "academics", "en",
     ["Cryptography", "intrusion detection"], [CSE_RES]),
    ("A013", "How many MOU partner organisations does the CSE department list?", "academics", "en",
     ["6"], [CSE_MOU]),
    ("A014", "Name a student listed among the notable alumni of the CSE department.", "academics", "en",
     ["Mohammad Ashraful Islam"], [CSE_ALUMNI]),
    ("A015", "What does the notable CSE alumnus do professionally?", "academics", "en",
     ["cybersecurity"], [CSE_ALUMNI]),
    ("A016", "How many notices are listed on the CSE department's notice and events page?",
     "academics", "en", ["16"], [CSE_NOTICE]),
    ("A017", "What is the most recent notice listed on the CSE department page?", "academics", "en",
     ["Durga Puja"], [CSE_NOTICE]),
    ("A018", "Which notice mentions the Tobacco Control Amendment Act?", "academics", "en",
     ["Tobacco Control"], [CSE_NOTICE]),
    ("A019", "Which notice announces the summer vacation and Janmashtami?", "academics", "en",
     ["Summer Vacation", "Janmashtami"], [CSE_NOTICE]),
    ("A020", "Which CSE event mentions scholarships and waivers?", "academics", "en",
     ["Fall Admission Fest", "Scholarships"], [CSE_NOTICE]),

    # ---- the programme and its curriculum --------------------------------
    ("A021", "How many credit hours does the BSc in CSE curriculum have?", "course", "en",
     ["140"], [CSE_CURR]),
    ("A022", "Over how many semesters is the BSc in CSE curriculum spread?", "course", "en",
     ["8"], [CSE_CURR]),
    ("A023", "How many credits does the BSc in CSE programme carry?", "course", "en",
     ["134"], [ALL_PROG, CSE_PROG]),
    ("A024", "How long does the BSc in CSE programme take, and how many semesters does it have?",
     "course", "en", ["4 Years", "12 Semesters"], [CSE_PROG]),
    ("A025", "Is the BSc in CSE programme UGC approved?", "course", "en",
     ["UGC approved"], [UGC, PU_MAIN]),
    ("A026", "Which syllabus version does the CSE curriculum page archive for reference?", "course", "en",
     ["Version 2"], [CSE_CURR]),
    ("A027", "On which days are classes held for the BSc in CSE weekend batch?", "course", "en",
     ["Friday", "Saturday"], [CSE_PROG, ALL_PROG]),
    ("A028", "Which batch is designed for working professionals with flexible evening scheduling?",
     "course", "en", ["Evening"], [CSE_PROG, CSE_CURR]),
    ("A029", "Who is the weekend batch of BSc in CSE intended for?", "course", "en",
     ["working students"], [CSE_CURR]),
    ("A030", "Is there a separate curriculum for the weekend batch of CSE?", "course", "en",
     ["Weekend"], [CSE_CURR]),
    ("A031", "Which faculty offers a Weekend and Evening Batch MBA for BBA holders?", "course", "en",
     ["MBA for BBA Holders"], [ALL_PROG]),
    ("A032", "How many credits does the MBA for BBA holders programme have?", "course", "en",
     ["36"], [ALL_PROG, ADMISSIONS]),
    ("A033", "How many departments does Presidency University have?", "academics", "en",
     ["7"], [ALL_PROG]),
    ("A034", "How many credits does the BBA programme carry?", "course", "en",
     ["129"], [ALL_PROG]),
    ("A035", "Which programme has 141 credits for diploma-holding civil engineers?", "course", "en",
     ["Civil Engineering"], [ALL_PROG]),

    # ---- fees, admission, the registrar's office ------------------------
    ("A036", "What is the per-credit fee for the BSc in CSE weekend batch in BDT?", "fees", "en",
     ["3000"], [CSE_PROG]),
    ("A037", "What is the per-credit fee for the BSc in CSE evening batch in BDT?", "fees", "en",
     ["3000"], [CSE_PROG]),
    ("A038", "What is the per-credit fee for the BBA programme in BDT?", "fees", "en",
     ["3500"], [ADMISSIONS]),
    ("A039", "What is the total cost of the BBA programme in BDT?", "fees", "en",
     ["320,560"], [ADMISSIONS]),
    ("A040", "What is the per-credit fee for the MBA for BBA holders programme in BDT?", "fees", "en",
     ["3000"], [CSE_PROG]),
    ("A041", "Does the weekend batch of BSc in CSE have the same credit total as the regular batch?",
     "course", "en", ["140"], [CSE_PROG]),
    ("A042", "Who is the Registrar of Presidency University?", "admission", "en",
     ["Sakir Hossain"], [REGISTRAR]),
    ("A043", "What is the email address of the Registrar's office?", "admission", "en",
     ["registrar@pu.edu.bd"], [REGISTRAR, CONTACT]),
    ("A044", "Who is the Controller of Examinations?", "examination", "en",
     ["Zahedur Rahman"], [EXAMS]),
    ("A045", "What is the email address of the Controller of Examinations?", "examination", "en",
     ["controller@pu.edu.bd"], [EXAMS, CONTACT]),
    ("A046", "Who is the Deputy Controller of Examinations?", "examination", "en",
     ["Rumana Ahmed"], [EXAMS]),
    ("A047", "Who is the head of the Admission and Promotion Team?", "admission", "en",
     ["Deputy Director & Head, Admission & Public Relations"], [ADMISSION_TEAM]),
    ("A048", "Which phone number is listed for the head of the Admission and Promotion Team?",
     "admission", "en", ["1958066725"], [ADMISSION_TEAM]),
    ("A049", "What is the general phone number of the university?", "admission", "en",
     ["1766-554433"], [ADMIN_LOG, CONTACT]),
    ("A050", "Which email address is listed for the Coordinator of Academic Outreach, Md. Tanvir Sazzat?",
     "admission", "en", ["sazzat@pu.edu.bd"], [ADMISSION_TEAM]),
    ("A051", "Which semesters does the day batch of BSc in CSE run in, and when do they start?",
     "admission", "en", ["Spring", "January", "Fall", "July"], [ADMISSIONS]),
    ("A052", "On which days are the weekend batch classes held?", "course", "en",
     ["Friday", "Saturday"], [ALL_PROG, CSE_PROG]),
    ("A053", "Who is the Proctor of Presidency University?", "general", "en",
     ["Anisur Rahman"], [PROCTOR]),
    ("A054", "What is the email address of the Proctorial Office?", "general", "en",
     ["proctor@pu.edu.bd"], [PROCTOR]),
    ("A055", "What is the phone extension of the Deputy Proctor?", "general", "en",
     ["208"], [PROCTOR]),

    # ---- student affairs, clubs, careers ---------------------------------
    ("A056", "Which email address should students use to contact the Office of Student Affairs?",
     "general", "en", ["musfiqur@pu.edu.bd"], [STUDENT_AFFAIRS]),
    ("A057", "What responsibilities does the Proctorial Body have?", "general", "en",
     ["Mediation", "harmonious"], [PROCTOR]),
    ("A058", "What is the PU Programming Club dedicated to?", "general", "en",
     ["coding skills"], [CLUBS]),
    ("A059", "What activities does the PU Programming Club run?", "general", "en",
     ["workshops", "bootcamp"], [CLUBS]),
    ("A060", "Which email address should a job applicant use?", "general", "en",
     ["hr@pu.edu.bd"], [HRM, CAREERS]),
    ("A061", "What positions are advertised on the careers page?", "general", "en",
     ["IT Support Specialist", "Accounts Officer"], [CAREERS]),
    ("A062", "What does the office of the library staff list contain?", "general", "en",
     ["Taslima Khatun"], [LIB_OFFICE]),
    ("A063", "Which administrative offices exist at the university?", "general", "en",
     ["Registrar", "Controller"], [ADMIN]),
    ("A064", "What is the role of the Syndicate in the university?", "general", "en",
     ["executive body"], [SYNDICATE]),
    ("A065", "What is the role of the Board of Trustees?", "general", "en",
     ["highest governing body"], [BOT]),

    # ---- the university itself ------------------------------------------
    ("A066", "When was Presidency University established?", "general", "en",
     ["2003"], [HISTORY, CSE, CHANCELLOR]),
    ("A067", "In which year did Presidency University open its doors to students?",
     "general", "en", ["2003"], [HISTORY]),
    ("A068", "Who is the principal sponsor of Presidency University?", "general", "en",
     ["Muslehuddin Ahmad"], [HISTORY]),
    ("A069", "In which year did Mr. Muslehuddin Ahmad first propose establishing a private university in Bangladesh?",
     "general", "en", ["1988"], [HISTORY]),
    ("A070", "Which act authorised private universities in Bangladesh?", "general", "en",
     ["Private University Act 1992"], [HISTORY, ACCREDIT, "UGC Compliance"]),
    ("A071", "Which body accredits Presidency University in Bangladesh?", "general", "en",
     ["University Grants Commission"], [ACCREDIT]),
    ("A072", "Which international bodies recognise the university?", "general", "en",
     ["Commonwealth Universities", "International Association of Universities"], [ACCREDIT]),
    ("A073", "Who is the Vice-Chancellor of Presidency University?", "general", "en",
     ["Abdul Mannan Chowdhury"], [VC]),
    ("A074", "What are the core values of Presidency University?", "general", "en",
     ["Excellence", "Integrity", "Innovation"], [VALUES]),
    ("A075", "What does the university say its vision is?", "general", "en",
     ["welfare of humanity"], [PU_MAIN]),
    ("A076", "What is the main objective of the university as stated in its mission?", "general", "en",
     ["human resources"], [PU_MAIN]),
    ("A077", "What does the university offer students who have financial need?", "general", "en",
     ["scholarships", "tuition waivers"], [WHY]),
    ("A078", "What infrastructure does the university offer on campus?", "general", "en",
     ["Wi-Fi", "Smartboards"], [WHY]),
    ("A079", "What labs does the university say it has?", "general", "en",
     ["robotics", "digital design"], [WHY]),
    ("A080", "Where is the university located?", "general", "en",
     ["Gulshan-2", "Dhaka"], [ADMIN_LOG, CONTACT, PU_CAMPUS]),
    ("A081", "What kinds of policies does the university operate under?", "general", "en",
     ["academic affairs", "student conduct"], [POLICIES]),

    # ---- facilities ------------------------------------------------------
    ("A082", "How many books may a student borrow from the library, and for how long?", "facilities", "en",
     ["2 books", "15 days"], [LIBRARY]),
    ("A083", "How many books may full-time faculty borrow from the library, and for how long?",
     "facilities", "en", ["7 books", "6 months"], [LIBRARY]),
    ("A084", "How many books may administrative staff borrow from the library, and for how long?",
     "facilities", "en", ["3 books", "1 month"], [LIBRARY]),
    ("A085", "What is the daily fine for a book not returned on time?", "facilities", "en",
     ["20"], [LIBRARY]),
    ("A086", "What is the daily fine for a CD or DVD-ROM not returned?", "facilities", "en",
     ["5"], [LIBRARY]),
    ("A087", "What is the charge to replace a lost library card?", "facilities", "en",
     ["Library Card Replacement", "100"], [LIBRARY]),
    ("A088", "How many routes and stops does the university transport service run?", "facilities", "en",
     ["3 Routes", "9 Stops"], [TRANSPORT_FACILITY]),
    ("A089", "What facilities does the computer laboratory have?", "facilities", "en",
     ["latest hardware", "software"], [LAB]),
    ("A090", "What is the emergency contact number of the medical centre?", "facilities", "en",
     ["01958-657249"], [MEDICAL]),
    ("A091", "When is the medical centre open on Fridays?", "facilities", "en",
     ["1:00 PM"], [MEDICAL]),
    ("A092", "What facilities does the sports complex offer?", "facilities", "en",
     ["Cricket ground", "Football field", "Basketball court"], [SPORTS]),
    ("A093", "What does the university cafeteria serve?", "facilities", "en",
     ["meals", "snacks", "beverages"], [CAFETERIA]),
    ("A094", "What transport service does the university operate?", "facilities", "en",
     ["fleet of buses"], [TRANSPORT]),

    # ---- notices, events, and the Bangla subset --------------------------
    ("A095", "Which categories of information does the university say it publicly discloses?",
     "general", "en", ["Institutional Information", "Student Enrollment"], [DISCLOSURE]),
    ("A096", "Which blog post announces the Fall Admission Fest 2026?", "general", "en",
     ["Fall Admission Fest"], [NOTICES]),
    ("A097", "What was the date of the holiday notice for Eid-e-Milad-un-Nabi?", "general", "en",
     ["25 Aug, 2026"], [NOTICES]),
    ("A098", "What festivals does the university celebrate?", "general", "en",
     ["Pohela Boishakh", "Rabindra", "Nazrul"], ["Annual Festivals"]),
    ("A099", "Which faculties and schools does the university run?", "general", "en",
     ["Business", "Engineering"], ["Presidency University: Campus, Faculties, Admission and CSE Faculty"]),
    ("A100", "Where is the Gulshan-2 campus of the university?", "general", "en",
     ["Road # 92", "Dhaka-1212"], ["Presidency University: Campus, Faculties, Admission and CSE Faculty"]),
    ("A101", "Which CSE faculty member is noted as the Program Coordinator for the CSE weekend programme?",
     "faculty", "en", ["Minhazul Alam"], ["Presidency University: Campus, Faculties, Admission and CSE Faculty"]),
    ("A102", "How must candidates complete their admission formalities?", "admission", "en",
     ["Academic Calendar"], ["Presidency University: Campus, Faculties, Admission and CSE Faculty"]),
    ("A103", "How do students register for courses after admission?", "admission", "en",
     ["respective departments"], ["Presidency University: Campus, Faculties, Admission and CSE Faculty"]),
    # Bangla: the admissions FAQ and the Bangla notice titles.
    ("A104", "প্রেসিডেন্সি ইউনিভার্সিটিতে কোন সালে এডমিশন ফেস্ট অনুষ্ঠিত হয়েছে?", "fees", "bn",
     ["এডমিশন ফেস্ট", "২০২৬"], [PU_MAIN]),
    ("A105", "প্রেসিডেন্সি ইউনিভার্সিটিতে স্কলারশিপ কীভাবে পাওয়া যায়?", "fees", "bn",
     ["স্কলারশিপ"], [PU_MAIN]),
    ("A106", "ভর্তির জন্য কী কী শিক্ষাগত যোগ্যতা লাগে?", "admission", "bn",
     ["GPA"], [ADMISSIONS]),
    ("A107", "প্রেসিডেন্সি ইউনিভার্সিটিতে শহীদ দিবস ও আন্তর্জাতিক মাতৃভাষা দিবস উপলক্ষ্যে কী আয়োজন করা হয়েছিল?",
     "general", "bn", ["আলোচনা সভা"], [CSE_NOTICE]),
    ("A108", "মাতৃভাষার সম্মানে আলোচনা সভা কবে অনুষ্ঠিত হয়?", "general", "bn",
     ["২০২৬"], [CSE_NOTICE]),
    ("A109", "What are the departmental notice categories shown on the CSE notices page?",
     "general", "en", ["Notice", "Events"], [CSE_NOTICE]),
    ("A110", "What does the university say about disclosure of information?", "general", "en",
     ["Disclosure", "transparency"], ["Disclosure"]),
    ("A111", "What does the annual report section contain?", "general", "en",
     ["Academic Performance Report", "Financial Statements"], ["Annual Report"]),
    ("A112", "What does the university rank page say about its standing?", "general", "en",
     ["top private universities"], ["University Ranking"]),
    ("A113", "What is the message from the Chancellor about the university?", "general", "en",
     ["dynamic centers of higher learning"], [CHANCELLOR]),
    ("A114", "What does the Vice-Chancellor say about affordable education?", "general", "en",
     ["accessible education", "affordable"], [VC]),
    ("A115", "Which dean leads the School of Business?", "faculty", "en",
     ["Abul Kalam"], [DEANS]),
    ("A116", "Who leads the School of Law?", "faculty", "en",
     ["Azharul Islam"], [DEANS]),
    ("A117", "Who is the system administrator in the IT office?", "general", "en",
     ["Hanifur Rahman"], ["IT Office"]),
    ("A118", "Who is the Head of Human Resource Management?", "general", "en",
     ["Ziaul Amin"], ["Human Resource Management (HRM)"]),
    ("A119", "Who directs Admin and Logistics?", "general", "en",
     ["Afroza Helen"], ["Admin & Logistics"]),
    ("A120", "Who is the medical officer listed under Admin and Logistics?", "general", "en",
     ["Mousihin Afroditi"], ["Admin & Logistics"]),
]

# (id, question, category, language)
UNANSWERABLE: list[tuple] = [
    ("U001", "What is the hostel room rent per semester?", "facilities", "en"),
    ("U002", "How much does a meal cost in the university canteen?", "facilities", "en"),
    ("U003", "What is the Wi-Fi password for the campus network?", "facilities", "en"),
    ("U004", "Where can I find the CSE322 class timetable?", "course", "en"),
    ("U005", "Who teaches CSE322 this semester?", "course", "en"),
    ("U006", "What is the deadline for submitting the CSE322 assignment?", "course", "en"),
    ("U007", "How many students were admitted to CSE in the last intake?", "admission", "en"),
    ("U008", "What is the passing mark for the CSE322 midterm?", "examination", "en"),
    ("U009", "What is the tuition fee payment deadline for the fall semester?", "fees", "en"),
    ("U010", "What is the refund policy if I drop a course after the add-drop deadline?", "fees", "en"),
    ("U011", "When is the next CSE departmental advisory meeting?", "academics", "en"),
    ("U012", "Which laboratory do I go to for CSE322 practical classes?", "course", "en"),
    ("U013", "What is the monthly stipend for a teaching assistant?", "general", "en"),
    ("U014", "What is the minimum CGPA required for semester registration?", "admission", "en"),
    ("U015", "How much does one trip on the university bus cost?", "facilities", "en"),
    ("U016", "How many marks are allocated for the CSE322 mid-term examination?", "examination", "en"),
    ("U017", "Where do I collect my transcript?", "admission", "en"),
    ("U018", "What is the exam centre for the CSE semester final?", "examination", "en"),
    ("U019", "How many lab classes are there per week in CSE322?", "course", "en"),
    ("U020", "What is the attendance requirement to sit for the final exam?", "examination", "en"),
    ("U021", "Which professor supervises the final year project?", "faculty", "en"),
    ("U022", "What is the deadline for the project proposal submission?", "course", "en"),
    ("U023", "How do I apply for a leave of absence?", "general", "en"),
    ("U024", "What time do the university buses depart from the campus?", "facilities", "en"),
    ("U025", "What is the dress code on campus?", "general", "en"),
    ("U026", "Which canteen outlet is open on Fridays?", "facilities", "en"),
    ("U027", "How do I get a new student ID card?", "general", "en"),
    ("U028", "How do I complain about a mark in a course?", "examination", "en"),
    ("U029", "What is the maximum number of credits a student can take in a semester?", "course", "en"),
    ("U030", "Which courses are offered in the fifth semester of CSE?", "course", "en"),
    ("U031", "What is the lab fee for CSE courses?", "fees", "en"),
    ("U032", "How do I get my marksheet corrected?", "examination", "en"),
    ("U033", "What is the tuition fee refund timeline?", "fees", "en"),
    ("U034", "Which national test do I need to qualify for admission?", "admission", "en"),
    ("U035", "How many seats are available in the CSE programme each year?", "admission", "en"),
    ("U036", "What is the name of the university cafeteria vendor?", "facilities", "en"),
    ("U037", "How do I access the campus Wi-Fi as a guest?", "facilities", "en"),
    ("U038", "Which room number is the CSE department office in?", "general", "en"),
    ("U039", "How many CSE students are in the final year right now?", "academics", "en"),
    ("U040", "What is the salary of a newly appointed CSE lecturer?", "general", "en"),
]


# Accepted surface forms for a keyword.
#
# The corpus states some facts in both scripts -- the Bangla notice titles
# and the English navigation around them describe the same events -- and a
# student may answer a Bangla question in either script.  These alternatives
# are the *same fact* written a different way, never a weaker test.  The
# canonical keyword is always the corpus-verified form; the alternative is
# either stated in the corpus too, or the same term in the other script.
KEYWORD_ALTERNATIVES: dict[str, dict[str, list[str]]] = {
    "A104": {"এডমিশন ফেস্ট": ["Admission Fest"], "২০২৬": ["2026"]},
    "A105": {"স্কলারশিপ": ["scholarship", "Scholarship", "100% scholarship"]},
    "A106": {"GPA": ["CGPA", "2.5"]},
    "A107": {"আলোচনা সভা": ["discussion meeting"]},
    "A108": {"২০২৬": ["2026"]},
    "A097": {"25 Aug, 2026": ["25 Aug 2026", "Aug 25, 2026"]},
    # The corpus states the CSE credit total two ways -- "140 credit hours"
    # and "134+6 Credit Hours" -- and the BBA total as "129+3".  Both are
    # corpus-grounded answers to the same question, so both are accepted.
    "A021": {"140": ["134+6"]},
    "A023": {"134": ["134+6"]},
    "A034": {"129": ["129+3"]},
    "A041": {"140": ["134+6"]},
}


def build() -> list[BenchmarkQuestion]:
    questions: list[BenchmarkQuestion] = []
    for qid, text, category, language, keywords, documents in ANSWERABLE:
        questions.append(
            BenchmarkQuestion(
                id=qid,
                question=text,
                answerable=True,
                category=category,
                language=language,
                expected_keywords=list(keywords),
                expected_documents=list(documents),
                keyword_alternatives=dict(KEYWORD_ALTERNATIVES.get(qid, {})),
            )
        )
    for qid, text, category, language in UNANSWERABLE:
        questions.append(
            BenchmarkQuestion(
                id=qid,
                question=text,
                answerable=False,
                category=category,
                language=language,
            )
        )
    return questions


def main() -> int:
    questions = build()

    ids = [q.id for q in questions]
    if len(ids) != len(set(ids)):
        print("duplicate question ids")
        return 1

    answerable = [q for q in questions if q.answerable]
    unanswerable = [q for q in questions if not q.answerable]
    print(f"answerable   : {len(answerable)}")
    print(f"unanswerable : {len(unanswerable)}")
    print(f"total        : {len(questions)}")

    from collections import Counter

    print("\ncategories:", dict(Counter(q.category for q in questions)))
    print("languages :", dict(Counter(q.language for q in questions)))

    target = ROOT / "benchmark" / "questions.json"
    save_benchmark(questions, target)
    print(f"\nwritten to {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
