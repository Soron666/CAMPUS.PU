"""Runtime configuration for CAMPUS.PU.

Every knob can be overridden with a ``CAMPUS_PU_<NAME>`` environment
variable, which keeps the CLI, the API and the test suite pointed at the
same settings object without threading arguments through every call.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parent

_ENV_PREFIX = "CAMPUS_PU_"


def shared_accounts_dir() -> Path:
    """Where the student accounts live, for every copy on this machine.

    The student has a lot of copies of CAMPUS.PU, and a connection is
    worth nothing when it is only in one of them: "I have to connect it
    every time" is what a per-copy accounts database makes a student
    say.  So the accounts -- the account, its connections, its
    conversations, its records and the key it is encrypted with -- live
    in one place on the machine, and every copy reads and writes that
    place.

    The place is deliberately **not** inside a project.  A copy that is
    moved, copied or thrown away must not take the student's own
    account with it, and a copy that is unpacked over another must not
    overwrite it.

    It can be moved with ``CAMPUS_PU_ACCOUNTS_DIR``.
    """

    override = os.environ.get("CAMPUS_PU_ACCOUNTS_DIR")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(
            Path.home() / "AppData" / "Local"
        )
        return Path(base) / "CAMPUS.PU"
    return Path.home() / ".local" / "share" / "campus-pu"


def load_dotenv(path: Path | None = None) -> None:
    """Read ``KEY=value`` lines from ``.env`` beside the code.

    This is where a Gemini API key goes, so it never has to be typed
    into a terminal or committed.  Variables that are already set in the
    environment win, and a missing file is not an error.  ``.env`` is in
    ``.gitignore`` and is excluded from the package.
    """

    target = path or (PROJECT_ROOT / ".env")
    try:
        lines = target.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key.lower().startswith("export "):
            key = key[7:].strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


load_dotenv()


def _env(name: str) -> str | None:
    value = os.environ.get(_ENV_PREFIX + name.upper())
    return value if value not in (None, "") else None


def _env_bool(name: str, default: bool) -> bool:
    raw = _env(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_float(name: str, default: float) -> float:
    raw = _env(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


@dataclass
class Settings:
    """Everything the assistant needs to know to run."""

    # --- filesystem layout -------------------------------------------------
    root: Path = PROJECT_ROOT
    corpus_dir: Path = PROJECT_ROOT / "corpus"
    index_dir: Path = PROJECT_ROOT / "index"
    cache_dir: Path = PROJECT_ROOT / ".cache"
    #: The student accounts, in one SQLite file, in one place on this
    #: machine -- shared by every copy of CAMPUS.PU, so a connection
    #: the student made once is a connection they keep.  It lives
    #: outside the project rather than beside the corpus: the corpus is
    #: the university's public material, the accounts are the
    #: students' own, and mixing the two would put one person's record
    #: where another's project might sweep it up.
    accounts_db: Path = shared_accounts_dir() / "accounts.db"
    #: The key that encrypts the SIMS passwords.  It is created on first
    #: use with restrictive permissions and it never leaves the machine.
    accounts_key: Path = shared_accounts_dir() / "master.key"
    #: Where the accounts of an **older** copy of CAMPUS.PU live, so
    #: that they can be brought into the shared place once, with their
    #: connections.  Nothing is ever taken away from here.
    legacy_accounts_db: Path = PROJECT_ROOT / "data" / "accounts.db"
    legacy_accounts_key: Path = PROJECT_ROOT / "data" / "master.key"
    #: The linked phone's own folder: the session, the bridge's files and
    #: the messages it has received.  It lives **with the accounts**, so a
    #: phone that is linked belongs to the account that linked it and
    #: follows that account from one copy of CAMPUS.PU to the next --
    #: the same rule the accounts themselves follow.
    phone_dir: Path = shared_accounts_dir() / "phone"

    # --- where the student's record is -----------------------------------
    #: Where SIMS is.  It is a setting and not a word in the code, so a
    #: deployment that keeps its student record somewhere else can say
    #: so -- and so the connector can be pointed at a SIMS of a test's
    #: own making, which is how the end-to-end test of the sign-in and
    #: the attendance is written.
    sims_base_url: str = "http://sims.presidency.edu.bd"

    # --- who is using it ---------------------------------------------------
    # Recorded as the provenance of anything the student supplies, so a
    # citation can say who taught the assistant a fact.
    user_name: str = "Soron"

    #: The password that lets somebody in when the service is reachable
    #: from outside this machine.
    #:
    #: On this machine there is none, and that is right: nothing outside
    #: the machine can reach a service that listens on the loopback
    #: address, so a password here would be a wall in front of the
    #: student and nothing else.  It is not right on a LAN or on a
    #: server, where ``/knowledge/upload``, ``/corrections`` and
    #: ``PUT /settings/llm`` ask for no sign-in at all -- anybody who can
    #: reach the service can change what it knows and what it is told.
    #:
    #: So when the service is exposed, it is exposed **behind a
    #: password**, and this is that password.  An empty value means the
    #: service is not behind one.  It is never written to the accounts
    #: database and never sent to the browser: the browser is asked for
    #: it, and what it gets back is a cookie.
    access_password: str = ""

    # --- language model ----------------------------------------------------
    # auto -> Gemini when a key is configured, otherwise the offline stub.
    # There is no local model any more: Gemini is the only real backend.
    llm_provider: str = "auto"
    # The Gemini model to call.  An empty value means "let the provider
    # choose the default"; a name that is not a Gemini model name is
    # ignored by the provider rather than sent and rejected by Google.
    llm_model: str = ""
    llm_timeout_s: int = 180
    llm_temperature: float = 0.1
    # A grounded answer is a paragraph, a short list, or a small table.
    #
    # The old 400-token cap was measured against a 1B model generating on
    # this machine's CPU, where the cap *was* the worst-case latency: at
    # about 15 tokens a second, 900 tokens was a minute of the student's
    # time, and one question in ten ran all the way to the old cap for
    # padding nobody wanted to read.  Gemini generates on Google's
    # hardware, so that reasoning does not transfer: the same answer
    # arrives in about a second, and the cap now only decides how much
    # can be said, not how long the student waits.  A richer answer with
    # a table in it needs room, so the cap is raised to 1500.
    llm_max_tokens: int = 1500
    # Stop the generation the moment the answer starts repeating itself,
    # instead of generating the loop and throwing it away afterwards.
    # The rule is the same one the post-hoc cut uses, so the answer that
    # comes out is the same answer -- it just arrives sooner.
    llm_stop_on_repetition: bool = True

    # --- embeddings --------------------------------------------------------
    # auto -> try fastembed, then the deterministic hash backend.
    embedding_backend: str = "auto"
    embedding_model: str = ""
    embedding_dim: int = 384

    # --- retrieval ---------------------------------------------------------
    top_k_lexical: int = 40
    top_k_dense: int = 40
    # Ten passages rather than six: measured against the benchmark, the
    # right document appears in the top ten for 85% of answerable
    # questions against 84% in the top six, and the extra context costs
    # about 600 tokens.
    top_k_final: int = 6
    rrf_k: int = 60
    lexical_weight: float = 0.5
    dense_weight: float = 0.5
    # The weight of the third retrieval channel: the heading the
    # university filed a passage under.  It is a channel of its own
    # rather than part of the lexical weight, because it answers a
    # different question -- not "does this passage share words with the
    # question" but "did the university file this passage under a
    # heading that is about the question".
    heading_weight: float = 0.35
    # The weight of the fourth retrieval channel: the kind of schedule
    # the passage belongs to.  The university publishes two exam
    # schedules for the same programme -- one for the laboratory exams
    # and one for the written finals -- and the two say almost the same
    # words, so the words of the question cannot tell them apart.  A
    # question that says "lab" or "theory" or "final" names one of them,
    # and the passages of the other one are not evidence for it: the LAB
    # schedule holds the LAB date, the LAB room and the LAB teacher, and
    # a theory question answered with those is wrong in every detail.
    #
    # The weight is larger than the heading's because the signal is
    # certain when it is there -- the word LAB is written into the
    # header of the laboratory schedule -- while a heading is a hint.
    kind_weight: float = 1.2
    bm25_k1: float = 1.5
    bm25_b: float = 0.75

    # --- refusal gate ------------------------------------------------------
    # A question whose best supporting evidence scores below this on a
    # normalised 0..1 scale is answered with a refusal, not a guess.
    #
    # These two numbers are measured, not guessed.  The corpus changed --
    # tables now arrive with their labels, and the site's menus are gone --
    # and the evidence for a question the corpus does not cover got
    # stronger: a fee table that repeats "Per Credit Fee (BDT)" on every
    # row now covers the words of a fee question it cannot answer.  The
    # old thresholds (0.16 and 0.50) let that through: the refusal rate
    # on the 40 unanswerable benchmark questions fell from 65% to 38%
    # while the answer rate rose.  `diagnostics/calibrate_gate.py`
    # measures all 160 questions against the current index and sweeps
    # the two numbers.  The point below answers 109 of the 120 answerable
    # questions and lets the gate refuse 27 of the 40 unanswerable ones
    # -- better than the previous shipped system on both counts.
    refuse_threshold: float = 0.55
    # Minimum lexical evidence required from at least one chunk.
    refuse_min_lexical: float = 0.05
    # Share of the question's content words that must appear in the
    # retrieved evidence.  Two-thirds of the question's meaning words is
    # the bar; a question about the "exam fee" is not answered by a
    # passage that never mentions fees.
    refuse_min_coverage: float = 0.65

    # --- chunking ----------------------------------------------------------
    chunk_chars: int = 900
    chunk_overlap: int = 150
    chunk_min_chars: int = 80

    # --- personal connectors ------------------------------------------------
    # How often the linked phone is read while the service is up.  A
    # phone is not like the other sources: a message in a group chat is
    # a question being asked now, and the point of linking a phone is
    # that PUPA hears about it while the conversation is going on.
    #: The phone is read on the same clock as everything else.  It
    #: was eight seconds beside a sixty-second WhatsApp clock, and two
    #: clocks for one source is two clocks that can disagree about when a
    #: message arrived.  Ten seconds is the promise, so the phone keeps it.
    phone_poll_seconds: int = 10
    # How often the background refresher re-reads a signed-in student's
    # own record (SIMS, Classroom, Calendar, WhatsApp).  The student's
    # record changes without notice -- a mark is entered in the office, an
    # assignment is posted -- so a record that was read once and never
    # again is a record that goes stale.  The refresher keeps it current
    # while the student is using the assistant, and the answer never
    # waits on a fetch it did not ask for.
    #
    # It was fifteen minutes.  That is long enough for a student to be
    # told their CGPA is the one it was before the office entered their
    # next result, and the whole point of the assistant is that it knows
    # the student's record rather than a copy of it.  A minute is short
    # enough to be "current" and long enough not to hammer somebody
    # else's server: the fetch is skipped when the data is already fresh.
    #: Ten seconds, and the reason is the promise.  A student who
    #: asks "is my mark in yet" is asking about the last minute, so the
    #: record has to be re-read on a clock faster than a minute or the
    #: answer describes a record that is already a minute old.  Every
    #: source shares this one clock; what keeps the cost honest is the
    #: idle backoff in :mod:`campus_pu.refresh`, not a longer interval.
    connector_refresh_seconds: int = 10
    # Whether a question pulls the data it needs before it is answered.
    #
    # On by default, because a student asking about their record wants
    # the record as it is now.  The pull is bounded by
    # ``on_demand_refresh_timeout`` and it only touches the sources the
    # question names, so a source that is slow is given up on rather than
    # allowed to hold the question.
    on_demand_refresh: bool = True
    #: How long one source gets to answer before the question is made
    #: from the record already held.  Long enough for a SIMS sign-in and
    #: a page fetch, short enough that a student does not think the
    #: assistant has hung.
    on_demand_refresh_timeout: float = 10.0
    #: How long a question waits for the index to be rebuilt before it is
    #: answered from the index that is already there.
    #:
    #: It used to be a minute.  The rebuild takes half a minute -- the
    #: exam routines are PDFs and a PDF is read by OCR -- and a rebuild
    #: was started by every message that arrived in a group chat, so
    #: the index was almost always being rebuilt and every question
    #: waited a minute for it.
    #:
    #: So the rebuild is made cheap (the text of a document is kept
    #: between builds) and the wait is made short.  A question is not
    #: held hostage by a rebuild that a message started, and the
    #: student is told when the index is behind.
    reindex_wait_seconds: float = 8.0
    # Whether the refresher thread runs at all.  Off in the tests and in
    # the benchmark, where a background fetch would be noise.
    connector_refresh_enabled: bool = True
    # The token Meta's webhook handshake is checked against.  Without it
    # the handshake is refused, which is the point -- but it means the
    # incoming-messages door needs this set before Meta will talk to
    # the service.
    whatsapp_verify_token: str = ""
    # The address the service can be reached at from the internet.
    # Meta posts to a webhook on this machine, so it needs an address
    # the internet can see -- a tunnel, normally.  It is also the
    # address Google's consent screen sends the student back to.
    public_url: str = ""
    # Load the model and the retriever in the background when the server
    # starts, so the first question does not pay for loading them.
    warmup: bool = True

    # --- behaviour ---------------------------------------------------------
    citation_required: bool = True
    # Matched to a measurement, not a guess.  On CPU, the time a question
    # takes is dominated by evaluating the *prompt*, not by generating
    # the answer: gemma3:1b produced 17 tokens in 0.97 s while the
    # request took 51 s.  Halving the passages the model is shown (10 to
    # 4) halved the wall-clock latency per question from 46 s to 23 s,
    # with no measured loss of citation quality -- the retriever still
    # considers the top ten, and the answer is built from the best five.
    #
    # The second measurement is newer and sharper.  A prompt is read at
    # about seventy tokens a second on this CPU, and the passages are
    # the bulk of it: 4 218 characters with five passages, 3 555 with
    # four, 2 983 with three.  Every passage removed is about 240
    # tokens of reading, or three and a half seconds of waiting.
    #
    # **Four passages was tried and rejected**, and the reason is the
    # point of this note rather than the speed.  Over the whole
    # benchmark four passages looked harmless -- the refusal rate, the
    # retrieval hit rate and the citation accuracy did not move.  But
    # the questions are not all like that, and the one every student
    # asks is not: asked "What is the tuition fee for the BSc in CSE
    # programme?", the model with four passages gave the *total* in
    # 7 of 8 runs and the labelled per-credit figure in **none**; with
    # five passages it gave the labelled per-credit figure in **8 of
    # 8**.  The fifth passage is the row of the fee table that says
    # which figure is which, and without it the answer is a bare
    # number that a student would take to the fee office.
    #
    # So the number of passages is not a speed knob here.  The speed
    # comes from the model not being reloaded, from the answer not
    # running to the token cap, and from a loop being stopped while it
    # is being written (§5.45) -- none of which cost the student any
    # evidence.
    # Six, and not five.  The sixth passage is where the answer often
    # is: the passage with the medical centre's emergency contact is
    # rank six, behind four short blocks of site furniture that mention
    # "medical center" in a navigation line, and the retrieval
    # measurement puts two more answerable questions in the top six
    # than in the top five (112/120 against 110/120).  The cost is one
    # passage of prompt.
    max_sources_shown: int = 6

    # Whether the assistant may search the open web.
    #
    # The web is consulted for the questions that are *not* about this
    # university and not about this student -- what other universities
    # charge, how a grading system works elsewhere.  Those questions
    # have no answer in the corpus and would otherwise be refused, and a
    # refusal that could have been researched is a bad answer.
    #
    # A web result never enters the official corpus and never answers a
    # question about the university: that decision is made in code, in
    # :func:`campus_pu.integrations.websearch.question_is_external`.
    #
    # It is on by default because a student who asks a question of the
    # open web expects the open web to be consulted.
    #
    # The switch is ``CAMPUS_PU_WEB_SEARCH=0`` and it is read by
    # :func:`campus_pu.integrations.websearch.enabled`, not here.  It
    # has to work in every construction path -- a process that built its
    # settings with ``Settings()`` rather than ``Settings.from_env()``
    # would otherwise ignore it, and the test suite does exactly that.
    # The field is the *capability*; the environment can veto it.
    web_search: bool = True
    verbose: bool = False

    # ------------------------------------------------------------------
    @property
    def data_dir(self) -> Path:
        """Where the student's own files live.

        ``CAMPUS_PU_DATA_DIR`` moves it for the installed project only, so
        the test suite cannot write into a real student's folder.
        """

        override = os.environ.get("CAMPUS_PU_DATA_DIR")
        if override and Path(self.root) == PROJECT_ROOT:
            return Path(override)
        return Path(self.root) / "data"

    def ensure_dirs(self) -> None:
        for path in (
            self.corpus_dir,
            self.index_dir,
            self.cache_dir,
            self.accounts_db.parent,
            self.accounts_key.parent,
            self.legacy_accounts_db.parent,
            self.legacy_accounts_key.parent,
            self.phone_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)

    def index_path(self, name: str) -> Path:
        return self.index_dir / name

    @classmethod
    def from_env(cls, **overrides: Any) -> "Settings":
        """Build settings from defaults, then environment, then explicit overrides."""

        def pick(name: str, caster) -> Any:
            """Environment over dataclass default.

            The fallback comes from the dataclass itself, so a default can
            never drift between the field and the loader.  It did: the
            loader passed an empty string for ``llm_model``, the provider
            then fell back to a model nobody had installed, and every
            answer came back empty with only a warning to say so.
            """

            fallback = getattr(cls, name)
            raw = _env(name)
            if raw is None:
                return fallback
            try:
                return caster(raw)
            except (TypeError, ValueError):
                return fallback

        settings = cls(
            user_name=pick("user_name", str),
            llm_provider=pick("llm_provider", str),
            llm_model=pick("llm_model", str),
            embedding_backend=pick("embedding_backend", str),
            embedding_model=pick("embedding_model", str),
            accounts_db=pick("accounts_db", Path),
            accounts_key=pick("accounts_key", Path),
            legacy_accounts_db=pick("legacy_accounts_db", Path),
            legacy_accounts_key=pick("legacy_accounts_key", Path),
            phone_dir=pick("phone_dir", Path),
            sims_base_url=pick("sims_base_url", str),
            access_password=pick("access_password", str),
            top_k_lexical=pick("top_k_lexical", int),
            top_k_dense=pick("top_k_dense", int),
            top_k_final=pick("top_k_final", int),
            rrf_k=pick("rrf_k", int),
            lexical_weight=pick("lexical_weight", float),
            dense_weight=pick("dense_weight", float),
            heading_weight=pick("heading_weight", float),
            kind_weight=pick("kind_weight", float),
            refuse_threshold=pick("refuse_threshold", float),
            refuse_min_lexical=pick("refuse_min_lexical", float),
            refuse_min_coverage=pick("refuse_min_coverage", float),
            chunk_chars=pick("chunk_chars", int),
            chunk_overlap=pick("chunk_overlap", int),
            llm_temperature=pick("llm_temperature", float),
            llm_max_tokens=pick("llm_max_tokens", int),
            llm_stop_on_repetition=_env_bool("llm_stop_on_repetition", True),
            connector_refresh_seconds=pick("connector_refresh_seconds", int),
            phone_poll_seconds=pick("phone_poll_seconds", int),
            connector_refresh_enabled=_env_bool("connector_refresh_enabled", True),
            on_demand_refresh=_env_bool("on_demand_refresh", True),
            on_demand_refresh_timeout=pick("on_demand_refresh_timeout", float),
            whatsapp_verify_token=pick("whatsapp_verify_token", str),
            public_url=pick("public_url", str),
            warmup=_env_bool("warmup", True),
            verbose=_env_bool("verbose", False),
        )

        root = _env("root")
        if root:
            settings.root = Path(root).resolve()
            settings.corpus_dir = settings.root / "corpus"
            settings.index_dir = settings.root / "index"
            settings.cache_dir = settings.root / ".cache"
            # A copy that is told where it lives keeps everything of its
            # own -- the accounts as well -- so it is a separate
            # installation and there is nothing to bring across.
            settings.accounts_db = settings.root / "data" / "accounts.db"
            settings.accounts_key = settings.root / "data" / "master.key"
            settings.legacy_accounts_db = settings.root / "data" / "accounts.db"
            settings.legacy_accounts_key = settings.root / "data" / "master.key"
            settings.phone_dir = settings.root / "data" / "phone"

        for key, value in overrides.items():
            if value is None or not hasattr(settings, key):
                continue
            if key == "root":
                # Moving the root moves the directories with it, otherwise
                # an explicit root would be ignored by everything that
                # reads from corpus_dir or index_dir.
                settings.root = Path(value).resolve()
                settings.corpus_dir = settings.root / "corpus"
                settings.index_dir = settings.root / "index"
                settings.cache_dir = settings.root / ".cache"
                settings.accounts_db = settings.root / "data" / "accounts.db"
                settings.accounts_key = settings.root / "data" / "master.key"
                settings.legacy_accounts_db = settings.root / "data" / "accounts.db"
                settings.legacy_accounts_key = settings.root / "data" / "master.key"
                settings.phone_dir = settings.root / "data" / "phone"
                continue
            setattr(settings, key, value)

        # Keep the two retrieval weights summing to 1 so the fused score stays
        # in a predictable range.
        total = settings.lexical_weight + settings.dense_weight
        if total <= 0:
            settings.lexical_weight = 0.5
            settings.dense_weight = 0.5
        else:
            settings.lexical_weight /= total
            settings.dense_weight /= total

        return settings

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for f in fields(self):
            value = getattr(self, f.name)
            out[f.name] = str(value) if isinstance(value, Path) else value
        # The access password is a secret, and this dictionary is the
        # shape a diagnostic would print.  It says whether a password is
        # set, never what it is.
        if out.get("access_password"):
            out["access_password"] = "***"
        return out
