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
    #: The student accounts, in one SQLite file.  It lives beside the
    #: corpus rather than inside it: the corpus is the university's
    #: public material, the accounts are the students' own, and mixing
    #: the two would put one person's record where another's project
    #: might sweep it up.
    accounts_db: Path = PROJECT_ROOT / "data" / "accounts.db"
    #: The key that encrypts the SIMS passwords.  It is created on first
    #: use with restrictive permissions and it never leaves the machine.
    accounts_key: Path = PROJECT_ROOT / "data" / "master.key"

    # --- who is using it ---------------------------------------------------
    # Recorded as the provenance of anything the student supplies, so a
    # citation can say who taught the assistant a fact.
    user_name: str = "Soron"

    # --- language model ----------------------------------------------------
    # auto -> try ollama, then a plain completion API, then the offline stub.
    llm_provider: str = "auto"
    # Gemma 3 1B is the floor of the laptop tier: it runs on an 8 GB
    # machine with no GPU and is small enough to keep on disk.  The
    # proposal's target for that tier is a 3B model, so a run with this
    # model is a lower bound on the tier, not the tier itself.
    llm_model: str = "gemma3:1b"
    llm_timeout_s: int = 180
    llm_temperature: float = 0.1
    # A grounded answer is a paragraph or a short list.  Letting a small
    # model generate 900 tokens only invites padding.
    #
    # Measured, not guessed.  On this machine the answer costs about
    # 15 tokens a second, so the token cap *is* the worst-case
    # latency: 900 tokens is a minute of the student's time, and the
    # measurement showed one question in ten running all the way to the
    # old 900-token cap -- 47 seconds -- for an answer that was
    # unreadable padding.  A grounded answer that is worth reading is
    # well under 400 tokens, and the answers measured on the
    # benchmark average 87.  The cap is the brake on the tail, and the
    # repetition stop below catches the other kind of runaway.
    llm_max_tokens: int = 400
    # Stop the generation the moment the answer starts repeating itself,
    # instead of generating the loop and throwing it away afterwards.
    # The rule is the same one the post-hoc cut uses, so the answer that
    # comes out is the same answer -- it just arrives sooner.
    llm_stop_on_repetition: bool = True

    # --- embeddings --------------------------------------------------------
    # auto -> try fastembed, then ollama, then the deterministic hash backend.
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

    # --- ollama ------------------------------------------------------------
    ollama_host: str = "http://127.0.0.1:11434"
    ollama_keep_alive: str = "10m"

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
    max_sources_shown: int = 5
    verbose: bool = False

    # ------------------------------------------------------------------
    def ensure_dirs(self) -> None:
        for path in (
            self.corpus_dir,
            self.index_dir,
            self.cache_dir,
            self.accounts_db.parent,
            self.accounts_key.parent,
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
            top_k_lexical=pick("top_k_lexical", int),
            top_k_dense=pick("top_k_dense", int),
            top_k_final=pick("top_k_final", int),
            rrf_k=pick("rrf_k", int),
            lexical_weight=pick("lexical_weight", float),
            dense_weight=pick("dense_weight", float),
            refuse_threshold=pick("refuse_threshold", float),
            refuse_min_lexical=pick("refuse_min_lexical", float),
            refuse_min_coverage=pick("refuse_min_coverage", float),
            chunk_chars=pick("chunk_chars", int),
            chunk_overlap=pick("chunk_overlap", int),
            ollama_host=pick("ollama_host", str),
            llm_temperature=pick("llm_temperature", float),
            llm_max_tokens=pick("llm_max_tokens", int),
            llm_stop_on_repetition=_env_bool("llm_stop_on_repetition", True),
            ollama_keep_alive=pick("ollama_keep_alive", str),
            verbose=_env_bool("verbose", False),
        )

        root = _env("root")
        if root:
            settings.root = Path(root).resolve()
            settings.corpus_dir = settings.root / "corpus"
            settings.index_dir = settings.root / "index"
            settings.cache_dir = settings.root / ".cache"
            settings.accounts_db = settings.root / "data" / "accounts.db"
            settings.accounts_key = settings.root / "data" / "master.key"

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
        return out
