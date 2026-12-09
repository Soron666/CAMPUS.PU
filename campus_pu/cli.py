"""Command line interface for CAMPUS.PU.

    campus-pu web            open the chat interface in the browser
    campus-pu chat           the same, in the terminal
    campus-pu ingest         build the index from the corpus directory
    campus-pu search         show what the retriever retrieves, and why
    campus-pu ask            ask a question and get a cited answer
    campus-pu doctor         check the install and prove the assistant answers
    campus-pu eval           run the benchmark and print the report
    campus-pu serve          start the local API
    campus-pu status         show what is installed and what is indexed
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from .config import Settings
from .conversation import Conversation
from .corpus.pipeline import build_corpus
from .corpus.store import IndexStore
from .grounding.answerer import build_assistant
from .llm.http_providers import gemini_keys, resolve_gemini_model
from .llm.provider import build_provider, opencode_executable
from .retrieval.dense import build_backend
from .retrieval.hybrid import HybridRetriever
from .util import ensure_ascii_stream


# ----------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------

def _load(settings: Settings):
    store = IndexStore(settings)
    if not store.exists():
        print("No index found. Run 'campus-pu ingest' first.")
        raise SystemExit(2)
    index = store.load()
    retriever = HybridRetriever(index, settings)
    return index, retriever


def _embedding_mismatch(index, backend) -> str:
    """Why the dense half of the retrieval cannot run here, or "".

    The index keeps the name of the embedding model it was built with.
    If this machine can only produce vectors from a different model, the
    two cannot be compared -- the cosine is a number, but it is noise --
    so the retriever switches the dense half off.  This returns the
    sentence that says so, because a half-working retrieval that says
    nothing looks like a working one that simply answers less well.
    """

    if index is None or getattr(index, "embeddings", None) is None:
        return ""
    manifest = getattr(index, "manifest", None) or {}
    stamp_backend = str(manifest.get("embedding_backend", "") or "")
    stamp_model = str(manifest.get("embedding_model", "") or "")
    stamp_name = stamp_backend.split(" (")[0].strip().lower()
    if not stamp_name:
        return ""
    backend_name = str(getattr(backend, "name", "")).strip().lower()
    backend_model = str(getattr(backend, "model", "") or "")
    same = stamp_name == backend_name and (
        not stamp_model or not backend_model or stamp_model == backend_model
    )
    if same:
        return ""
    return (
        f"the index was built with {stamp_name} ({stamp_model or 'n/a'}) and this "
        f"machine has {backend_name} ({backend_model or 'n/a'})"
    )


def _print_sources(answer) -> None:
    if not answer.sources:
        return
    print("\nSources")
    print("-" * 60)
    for source in answer.sources:
        page = f"p. {source['page']}" if source.get("page") else "-"
        print(f"  [{source['label']}] {source['document']}  {page}")
        print(f"       {source['snippet']}")


def _print_citations(answer) -> None:
    report = answer.citations
    if not report or not report.total:
        return
    print("\nCitations")
    print("-" * 60)
    print(
        f"  {report.supported}/{report.total} citations point at a passage "
        f"that supports the sentence ({report.accuracy:.0%})."
    )
    for citation in report.citations:
        mark = "ok " if citation.support >= 0.35 else "weak"
        print(f"  [{mark}] {citation.label}  support={citation.support:.2f}")


# ----------------------------------------------------------------------
# commands
# ----------------------------------------------------------------------

def cmd_ingest(args: argparse.Namespace, settings: Settings) -> int:
    corpus_dir = Path(args.dir) if args.dir else Path(settings.corpus_dir)
    settings.corpus_dir = corpus_dir
    settings.ensure_dirs()

    print(f"Building the index from {corpus_dir}")
    started = time.perf_counter()
    result = build_corpus(settings, progress=True)
    elapsed = time.perf_counter() - started

    print(f"\n{result.summary()} in {elapsed:.1f}s")
    print(f"  embedding backend : {result.manifest.get('embedding_backend')}")
    print(f"  embedding model   : {result.manifest.get('embedding_model')}")
    if result.skipped:
        print("\nSkipped:")
        for reason in result.skipped:
            print(f"  - {reason}")
    return 0


def cmd_search(args: argparse.Namespace, settings: Settings) -> int:
    index, retriever = _load(settings)
    result = retriever.search(args.query, top_k=args.top_k)

    print(f"Query: {args.query}")
    print(
        f"confidence={result.confidence:.3f} "
        f"(lexical {result.lexical_confidence:.3f}, dense {result.dense_confidence:.3f}) "
        f"sufficient={result.sufficient}"
    )
    print(f"reason: {result.reason}\n")

    if not result.hits:
        print("  (nothing retrieved)")
        return 0

    for hit in result.hits:
        chunk = hit.chunk
        page = f"p. {chunk.page}" if chunk.page else "-"
        print(f"  [{hit.rank}] {chunk.title}  {page}  score={hit.score:.5f}")
        print(f"      {chunk.text[:220].strip()}")
        print()

    if args.explain:
        print("BM25 term contributions for the top hit")
        print("-" * 60)
        top = result.hits[0].chunk
        doc_index = next(
            (i for i, c in enumerate(index.chunks) if c.chunk_id == top.chunk_id), 0
        )
        for term in retriever.explain(args.query, doc_index)["terms"]:
            print(
                f"  {term['term']:<20} tf={term['tf']:<3} "
                f"idf={term['idf']:<8} contribution={term['contribution']}"
            )
    return 0


def cmd_ask(args: argparse.Namespace, settings: Settings) -> int:
    index, retriever = _load(settings)
    provider = build_provider(settings)
    assistant = build_assistant(settings, retriever, provider)
    # The question may arrive as several words from a launcher that
    # re-quotes it, so join them back together.
    question = " ".join(args.question)

    if args.json:
        answer = assistant.ask(question)
        print(json.dumps(answer.to_dict(), ensure_ascii=False, indent=2))
        return 0

    answer = assistant.ask(question)
    print(f"Q: {answer.question}\n")
    print(answer.text)

    if answer.refused:
        print(f"\n[refused] {answer.refusal_reason}")
    else:
        _print_citations(answer)
    _print_sources(answer)

    if answer.warnings:
        print("\nWarnings")
        for warning in answer.warnings:
            print(f"  - {warning}")

    print(
        f"\nprovider={answer.provider} model={answer.model or '-'} "
        f"confidence={answer.confidence:.3f} time={answer.elapsed_ms:.0f}ms"
    )
    return 0


def cmd_eval(args: argparse.Namespace, settings: Settings) -> int:
    from .eval.runner import run_benchmark

    index, retriever = _load(settings)
    provider = build_provider(settings)
    assistant = build_assistant(settings, retriever, provider)

    report = run_benchmark(
        assistant,
        settings,
        questions_path=Path(args.questions) if args.questions else None,
        limit=args.limit,
        start=args.start,
        output=Path(args.output) if args.output else None,
        verbose=args.verbose,
        workers=max(1, args.workers),
    )
    report.corpus = index.summary()

    print(report.render())

    if args.output:
        print(f"\nReport written to {args.output}")

    # A run in which the system could not answer some of the questions at
    # all is not a measurement.  The report counts those separately -- a
    # failed request is not a refusal -- but a report that is quietly
    # missing a fifth of its questions must not look like a clean run.
    errors = int(getattr(report.metrics, "errors", 0) or 0)
    if errors:
        print()
        print("=" * 62)
        print(f"WARNING: {errors} question(s) the system could not run at all.")
        print("  These are excluded from the answer and refusal rates, so")
        print("  the numbers above describe fewer questions than the set")
        print("  contains.  The usual cause is the model server dying")
        print("  mid-run: check that the Gemini API key is still good,")
        print("  then re-run the slice.  This run is not a measurement.")
        print("=" * 62)
        return 2

    # The `auto` provider chain is resolved once, when the run starts.
    # If the model server is down at that moment the whole run is
    # answered by the deterministic fallback, and it looks exactly as
    # healthy as a real one.  A run whose answers came from more than
    # one backend is not a measurement of either of them.
    used = report.providers_used()
    if len(used) > 1:
        detail = ", ".join(f"{name} x{count}" for name, count in sorted(used.items()))
        print()
        print("=" * 62)
        print(f"WARNING: this run mixed backends -- {detail}.")
        print("  The provider is chosen once, when the run starts, so a")
        print("  slice that began while the model server was down was")
        print("  answered by the fallback for every question.  Pin the")
        print("  backend (--llm gemini) and re-run the slice.")
        print("  This run is not a measurement.")
        print("=" * 62)
        return 2
    return 0


def _port_is_free(host: str, port: int) -> bool:
    """Is this port free to bind?"""

    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((host, port))
        except OSError:
            return False
    return True


def _campus_is_there(host: str, port: int) -> bool:
    """Is a CAMPUS.PU service already answering on this port?"""

    import json
    import urllib.error
    import urllib.request

    try:
        with urllib.request.urlopen(f"http://{host}:{port}/health", timeout=3) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError):
        return False
    return bool(payload.get("indexed") is not None)


def _resolve_port(host: str, port: int) -> tuple[int, bool]:
    """Find a port to serve on, and say whether one was already serving.

    Two cases matter and they are different:

    * **CAMPUS.PU is already running on that port.** Starting a second
      copy is the wrong answer.  The right answer is to open the browser
      at the service that is already there and say so.
    * **Something else owns the port.** Then CAMPUS.PU moves to the next
      free one and says which port it took, because a student who is
      told "the address is already in use" learns nothing and a student
      who is told "it is on 8078 now" can go there.
    """

    if _port_is_free(host, port):
        return port, False

    if _campus_is_there(host, port):
        return port, True

    for candidate in range(port + 1, port + 12):
        if _port_is_free(host, candidate):
            return candidate, False

    return port, False


def _run_server(app, settings: Settings, host: str, port: int, log_level: str) -> str:
    """Run the service until something asks it to stop.

    The stop paths are the ones the student expects: Ctrl+C, closing the
    console window, and the launcher going away.  They all end in the
    same place -- uvicorn closes the socket, the port is free again, and
    the next launch starts clean instead of finding a leftover process
    holding the port.
    """

    import uvicorn

    from .lifecycle import Service

    config = uvicorn.Config(app, host=host, port=port, log_level=log_level)
    server = uvicorn.Server(config)
    service = Service(settings, lambda: setattr(server, "should_exit", True))
    service.install()

    # The corpus may hold documents the index has never seen -- pages
    # collected on another machine, or collected while the service was
    # not running.  The rebuild happens in the background, so the
    # service is up straight away and the first answer already has the
    # new material.
    try:
        from .knowledge import index_is_stale, schedule_reindex

        if index_is_stale(settings):
            print("The index is behind the corpus; rebuilding it now.")
            schedule_reindex(settings)
    except Exception:  # noqa: BLE001 - the service must start either way
        pass

    try:
        server.run()
    finally:
        service.finish()
    return service.reason


def _is_loopback(host: str) -> bool:
    """Is this address one that only this machine can reach?

    ``127.0.0.1`` and ``::1`` are the loopback addresses, and so is
    ``localhost`` by name.  Anything else -- ``0.0.0.0``, a LAN
    address, a server's own name -- can be reached from outside.
    """

    return host in {"127.0.0.1", "::1", "localhost", "127.0.0.1:8077"}


def _refuses_to_expose_without_a_password(host: str, settings: Settings) -> str:
    """The reason this service must not be exposed, or an empty string.

    On this machine the service listens on the loopback address and
    nothing outside it can be reached, so there is nothing to lock.
    ``/knowledge/upload``, ``/corrections`` and ``PUT /settings/llm``
    ask for no sign-in, and that is fine -- the only person who can
    reach them is the student at the keyboard.

    On a LAN or on a server it is not fine.  Anybody who can reach the
    service can teach it something, correct it, or point it at another
    model, and the answers are the university's and the student's own.
    So a service that is exposed is exposed **behind a password**, and
    the command says so rather than letting it happen by accident.
    """

    if _is_loopback(host):
        return ""
    if settings.access_password:
        return ""
    return (
        "CAMPUS.PU would be reachable from other machines at %s, and it "
        "asks for no sign-in: anybody who can reach it can change what it "
        "knows and what it is told.\n"
        "  Set a password first -- CAMPUS_PU_ACCESS_PASSWORD=... -- or "
        "serve it on this machine alone with --host 127.0.0.1." % host
    )


def cmd_serve(args: argparse.Namespace, settings: Settings) -> int:
    from .api.app import create_app

    refusal = _refuses_to_expose_without_a_password(args.host, settings)
    if refusal:
        print(refusal)
        return 1

    port, already = _resolve_port(args.host, args.port)
    url = f"http://{args.host}:{port}"

    if already:
        print(f"CAMPUS.PU is already running at {url}")
        if args.open:
            _open_browser(url)
        return 0

    app = create_app(settings)
    print(f"CAMPUS.PU API on {url}")
    if args.open:
        _open_browser(url)
    reason = _run_server(app, settings, args.host, port, "info")
    if reason:
        print(f"CAMPUS.PU stopped ({reason}).")
    return 0


def _open_browser(url: str, delay: float = 1.2) -> None:
    """Open the default browser once the server is up.

    The browser is launched in a thread because the server has not
    finished starting when this is called, and a browser that opens a
    connection too early shows the student an error page instead of the
    chat.
    """

    import threading
    import time
    import webbrowser

    def run() -> None:
        time.sleep(delay)
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001 - a browser is a convenience
            pass

    threading.Thread(target=run, daemon=True).start()


def cmd_web(args: argparse.Namespace, settings: Settings) -> int:
    """The chat interface, in the browser.

    This is the same service as ``serve`` with the browser opened for
    you.  It is the way the program is meant to be used: a page that
    looks and behaves like a chat, with the answer typed out and the
    source of every claim one click away.
    """

    from .api.app import create_app

    refusal = _refuses_to_expose_without_a_password(args.host, settings)
    if refusal:
        print()
        print(f"  {refusal}")
        print()
        return 1

    port, already = _resolve_port(args.host, args.port)
    url = f"http://{args.host}:{port}"

    if already:
        # The common case after a double-click: the service is up, and
        # starting a second copy on the same port would fail.
        print()
        print("  CAMPUS.PU is already running")
        print(f"  {url}")
        print()
        print("  Opening it in your browser. To stop the service, close the")
        print("  other window, or press Ctrl+C there.")
        print()
        _open_browser(url, delay=0.4)
        return 0

    if port != args.port:
        print()
        print(f"  Port {args.port} is in use by something else, so CAMPUS.PU is")
        print(f"  serving on {port} instead:")
        print(f"  {url}")
        print()

    app = create_app(settings)
    print()
    print("  CAMPUS.PU")
    print(f"  {url}")
    print()
    print("  Answers come from the local corpus, with the source attached.")
    print("  Close this window, or press Ctrl+C here, to stop the service.")
    print("  'python -m campus_pu stop' stops a service that was left behind.")
    print()
    _open_browser(url)
    try:
        reason = _run_server(app, settings, args.host, port, "warning")
    except OSError as error:
        print()
        print(f"  CAMPUS.PU could not start: {error}")
        print(f"  Port {port} may have been taken while it was starting.")
        print()
        return 1
    if reason:
        print(f"  CAMPUS.PU stopped ({reason}).")
    return 0


def cmd_stop(args: argparse.Namespace, settings: Settings) -> int:
    """Stop a service that was started from this installation.

    Closing the console window is enough on a normal launch.  This is
    for the other case: a service that was started in the background,
    or from a window that has already gone, and is still holding the
    port.
    """

    from .lifecycle import describe_platform, stop_service

    stopped, pid = stop_service(settings)
    if not pid:
        print("No CAMPUS.PU service is running from this installation.")
        print(f"({describe_platform()})")
        return 0
    if stopped:
        print(f"Stopped CAMPUS.PU (pid {pid}).  The port is free again.")
        return 0
    print(f"CAMPUS.PU (pid {pid}) did not stop.")
    print("Close its window, or end the process by hand.")
    return 1


def cmd_add(args: argparse.Namespace, settings: Settings) -> int:
    """Teach it a document.

    The file is copied into ``corpus/manual/documents/`` with a record of
    where it came from, and the index is rebuilt.  The model is not
    trained: it is given a document to read.
    """

    from .knowledge import add_document
    from .knowledge import correction_from_answer  # noqa: F401 - keeps the import list obvious

    try:
        item = add_document(
            settings,
            args.path,
            title=args.title,
            source=args.source,
            notes=args.notes,
            supplied_by=settings.user_name,
        )
    except (FileNotFoundError, ValueError) as error:
        print(f"could not add it: {error}")
        return 1

    print(f"added: {item.title}")
    print(f"  file      : {item.path}")
    print(f"  authority : {item.authority}  (not an official document)")
    if item.source:
        print(f"  source    : {item.source}")
    print()
    print("rebuilding the index so it can be read from now on...")
    _reindex_and_report(settings)
    return 0


def cmd_correct(args: argparse.Namespace, settings: Settings) -> int:
    """Teach it an answer it got wrong."""

    from .knowledge import add_correction

    try:
        item = add_correction(
            settings,
            question=args.question,
            wrong_answer=args.wrong,
            correct_answer=args.answer,
            source=args.source,
            supplied_by=settings.user_name,
        )
    except ValueError as error:
        print(f"could not record it: {error}")
        return 1

    print(f"recorded: {item.title}")
    print(f"  authority : {item.authority}  (not an official document)")
    if item.source:
        print(f"  source    : {item.source}")
    print()
    print("rebuilding the index so it can be read from now on...")
    _reindex_and_report(settings)
    return 0


def cmd_question(args: argparse.Namespace, settings: Settings) -> int:
    """Teach it a hand-written question and answer."""

    from .knowledge import add_question_pair

    try:
        item = add_question_pair(
            settings,
            question=args.question,
            answer=args.answer,
            source=args.source,
            supplied_by=settings.user_name,
        )
    except ValueError as error:
        print(f"could not record it: {error}")
        return 1

    print(f"recorded: {item.title}")
    print(f"  authority : {item.authority}")
    print()
    print("rebuilding the index so it can be read from now on...")
    _reindex_and_report(settings)
    return 0


def cmd_teach(args: argparse.Namespace, settings: Settings) -> int:
    """List everything the student has taught it."""

    from .knowledge import knowledge_summary

    summary = knowledge_summary(settings)

    print("What you have taught CAMPUS.PU")
    print("=" * 60)
    if not summary["count"]:
        print("  nothing yet.")
        print()
        print("  add a document     :  campus-pu add <file> --source \"where it came from\"")
        print("  correct an answer  :  campus-pu correct \"the question\" --answer \"the right one\"")
        print("  write a Q and A     :  campus-pu question \"the question\" --answer \"the answer\"")
        print()
        print("  None of these trains the model.  They give it documents it can")
        print("  read and cite, which is the only kind of knowledge this system")
        print("  can point at.")
        return 0

    by_kind = summary["by_kind"]
    print(f"  {summary['count']} item(s): "
          f"{by_kind.get('document', 0)} document(s), "
          f"{by_kind.get('correction', 0)} correction(s), "
          f"{by_kind.get('question', 0)} question(s)")
    print()
    for item in summary["items"]:
        when = (item["supplied_at"] or "")[:10]
        print(f"  [{item['kind']}] {item['title']}")
        print(f"      authority : {item['authority']}")
        if item["source"]:
            print(f"      source    : {item['source']}")
        if item["supplied_by"]:
            print(f"      by        : {item['supplied_by']} on {when}")
        print()
    print("  Everything above is marked as supplied material, not as an")
    print("  official university document, and a citation that points at it")
    print("  says so.")
    return 0


def _reindex_and_report(settings: Settings) -> None:
    """Rebuild the index and say what happened."""

    from .knowledge import rebuild_index

    try:
        result = rebuild_index(settings)
    except Exception as error:  # noqa: BLE001 - reported, not raised
        print(f"  the index could not be rebuilt: {type(error).__name__}: {error}")
        return
    print(f"  {result.summary()}")
    if result.skipped:
        print(f"  skipped {len(result.skipped)} file(s):")
        for line in result.skipped[:5]:
            print(f"    - {line}")


def cmd_status(args: argparse.Namespace, settings: Settings) -> int:
    print("CAMPUS.PU status")
    print("=" * 60)

    store = IndexStore(settings)
    index = None
    if store.exists():
        index = store.load()
        summary = index.summary()
        print(f"  index          : {settings.index_dir}")
        print(f"  documents      : {summary['documents']}")
        print(f"  chunks         : {summary['chunks']}")
        print(f"  embedding      : {summary['embedding_backend']} "
              f"({summary['embedding_model'] or 'n/a'}, dim {summary['embedding_dim']})")
        print(f"  built at       : {summary['built_at']}")
    else:
        print(f"  index          : not built yet ({settings.index_dir})")

    print("\n  gemini api key :", end=" ")
    keys = gemini_keys()
    if keys:
        print(f"configured (model {resolve_gemini_model(settings.llm_model)})")
    else:
        print("not set -- set GEMINI_API_KEY to use Google Gemini")

    print("  opencode cli   :", end=" ")
    executable = opencode_executable()
    print(executable if executable else "not installed")

    provider = build_provider(settings)
    print(f"  chosen provider: {provider.name}")

    try:
        backend = build_backend(settings)
        print(f"  embedding bknd : {backend.name} ({backend.model})")
        mismatch = _embedding_mismatch(index, backend)
        if mismatch:
            print("  dense retrieval : OFF -- " + mismatch)
    except Exception as error:
        print(f"  embedding bknd : unavailable ({type(error).__name__})")
    return 0


# ----------------------------------------------------------------------
# entry point
# ----------------------------------------------------------------------

def cmd_chat(args: argparse.Namespace, settings: Settings) -> int:
    """An interactive question loop.

    This is the shape a student actually uses it in, and it is the first
    thing anyone should try: type a question, get an answer with its
    citations, or a refusal.  It works with whatever provider is
    available, and it says so when the model backend is down rather than
    pretending an empty answer is an answer.

    The loop keeps the conversation, so "what about the fees?" means the
    fees for whatever was just discussed.
    """

    index, retriever = _load(settings)
    provider = build_provider(settings)
    assistant = build_assistant(settings, retriever, provider)
    conversation = Conversation()

    print("CAMPUS.PU -- Presidency University, Department of CSE")
    print("Answers come from the local corpus, with citations. When the corpus")
    print("is silent, it says so. Type 'quit' to leave, 'help' for commands.")
    print()

    while True:
        try:
            question = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not question:
            continue
        lowered = question.lower()
        if lowered in {"quit", "exit", "q"}:
            return 0
        if lowered == "help":
            print("  ask a question in English or Bangla")
            print("  'search <text>'  show the passages that would be retrieved")
            print("  'new'            start a new conversation")
            print("  'quit'           leave")
            print()
            continue
        if lowered == "new":
            conversation.clear()
            print("[new conversation]")
            print()
            continue
        if lowered.startswith("search "):
            result = retriever.search(question[7:].strip(), top_k=args.top_k)
            print(f"confidence={result.confidence:.3f} sufficient={result.sufficient}")
            for hit in result.hits:
                print(f"  [{hit.rank}] {hit.chunk.title}")
                print(f"      {hit.chunk.text[:200].strip()}")
            print()
            continue

        answer = assistant.ask(question, history=conversation)
        conversation.add(
            question,
            answer.text,
            answer.refused,
            answer.sources,
        )
        print()
        print(answer.text)
        if answer.refused:
            print(f"\n[refused] {answer.refusal_reason}")
        else:
            _print_citations(answer)
        if answer.warnings:
            for warning in answer.warnings:
                print(f"[warning] {warning}")
        print()


def cmd_doctor(args: argparse.Namespace, settings: Settings) -> int:
    """Check that everything the assistant needs is actually there.

    A health check that does not generate anything proves only that the
    process is alive.  This one asks the model a question, so a
    misconfigured backend shows up here rather than as an empty answer
    served to a student.
    """

    problems: list[str] = []
    print("CAMPUS.PU doctor")
    print("=" * 60)

    print(f"python           : {sys.version.split()[0]}")
    print(f"project root     : {settings.root}")

    # A service that is still running is worth knowing about: it holds the
    # port, so the next launch finds a leftover process instead of a fresh
    # start.
    try:
        from .lifecycle import running_pid

        pid = running_pid(settings)
        if pid:
            print(f"service          : running (pid {pid})")
            print("                   'python -m campus_pu stop' stops it")
        else:
            print("service          : not running")
    except Exception:  # noqa: BLE001 - the check must never break the doctor
        pass

    index_dir = settings.index_dir
    documents = index_dir / "documents.json"
    chunks = index_dir / "chunks.jsonl"
    if documents.exists() and chunks.exists():
        try:
            count = sum(1 for _ in chunks.open(encoding="utf-8"))
            print(f"index            : {count} chunks in {index_dir}")
        except OSError as exc:
            problems.append(f"the index could not be read: {exc}")
    else:
        problems.append(
            f"no index in {index_dir} -- run  python -m campus_pu ingest"
        )

    # The index was built with one embedding model; this machine may only
    # be able to produce vectors from another.  When they do not match the
    # dense half of the retrieval is switched off rather than fed noise,
    # and that is a problem worth naming: the answers are found by keyword
    # matching alone.
    try:
        backend = build_backend(settings)
        store = IndexStore(settings)
        loaded = store.load() if store.exists() else None
        mismatch = _embedding_mismatch(loaded, backend)
        if mismatch:
            print(f"dense retrieval  : OFF -- {mismatch}")
            problems.append(
                "the index was built with a different embedding model than this "
                "machine has -- the dense half of the retrieval is switched "
                "off, so answers are found by keyword matching only. Install "
                "fastembed, or rebuild the index here, to get it back."
            )
    except Exception:  # noqa: BLE001 - the check must never break the doctor
        pass

    provider = build_provider(settings)
    print(f"llm provider     : {provider.name} ({getattr(provider, 'model', '?')})")

    # The OCR engines.  A document that is a **picture** of a document --
    # a scanned notice, a photographed exam routine -- has no characters
    # in it, and the only way in is an engine that reads pictures.  It is
    # not a fault that there is none: the assistant works without one.
    # It is worth knowing, because a scanned document that cannot be
    # read is a document the student believes was read.
    try:
        from .corpus import ocr as ocr_module

        engines = ocr_module.installed_engines()
        if engines:
            print(f"ocr engines      : {', '.join(engines)}")
            data = ocr_module.tessdata_path()
            if data:
                print(f"ocr languages    : {data}")
        else:
            print("ocr engines      : none (a scanned document cannot be read)")
            print(
                "                   'winget install UB-Mannheim.TesseractOCR' "
                "for Tesseract, or 'cargo install oar-ocr-cli' for OAR-OCR"
            )
    except Exception:  # noqa: BLE001 - the check must never break the doctor
        pass

    # The one real backend, and the key it needs.  Without a key the
    # system falls back to the deterministic answerer, which quotes the
    # corpus and cannot invent anything -- so the install is not broken,
    # but the answers are not the model's.
    keys = gemini_keys()
    if keys:
        print(f"gemini           : key configured ({resolve_gemini_model(settings.llm_model)})")
    else:
        print("gemini           : no API key")
        problems.append(
            "no Gemini API key -- set GEMINI_API_KEY, otherwise the answers "
            "come from the offline fallback rather than from the model"
        )

    # The doors that take something the student hands over.  They are
    # optional on purpose, so a missing one is reported as a note and
    # not as a broken installation -- but it is worth saying, because a
    # door that is not there looks like a refusal.
    try:
        from .api.app import MULTIPART_AVAILABLE

        print(
            "uploads          : "
            + ("available" if MULTIPART_AVAILABLE else "not available (python-multipart is not installed)")
        )
    except Exception:  # noqa: BLE001 - the import is the test
        print("uploads          : not available (python-multipart is not installed)")

    try:
        import openpyxl  # noqa: F401

        print("spreadsheets     : available (.xlsx is read)")
    except ImportError:
        print("spreadsheets     : not available (openpyxl is not installed)")

    # Pictures are read by Gemini and by nothing else, so the key is
    # what decides whether that door works.
    print(
        "pictures         : "
        + (
            f"available ({resolve_gemini_model('')} can read them)"
            if gemini_keys()
            else "not available (no Gemini API key to read them with)"
        )
    )

    if not problems:
        print()
        print("asking a question, because a health check that does not generate")
        print("anything proves only that the process is alive:")
        try:
            index, retriever = _load(settings)
            assistant = build_assistant(settings, retriever, provider)
            probes = [
                "How many credit hours does the BSc in CSE curriculum have?",
                "What is the emergency contact number of the medical centre?",
            ]
            answered = 0
            notes: list[str] = []
            for probe in probes:
                answer = assistant.ask(probe)
                if answer.text.strip() and not answer.refused:
                    answered += 1
                    print()
                    print(f"  Q: {probe}")
                    print("  " + answer.text.replace("\n", "\n  ")[:400])
                    # A citation that does not strongly support its sentence
                    # is a quality signal about the answer, not a broken
                    # installation.  It belongs in the notes.
                    notes.extend(answer.warnings)
            if not answered:
                problems.append(
                    "the assistant could not answer either probe question"
                )
            elif notes:
                print()
                print("notes (the install is fine; the answer quality is not):")
                for note in notes:
                    print(f"  - {note}")
        except Exception as exc:  # noqa: BLE001
            problems.append(f"asking a question failed: {exc}")

    print()
    if problems:
        print("PROBLEMS")
        print("-" * 60)
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print("everything checks out")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="campus-pu",
        description=(
            "CAMPUS.PU -- an assistant for Presidency University CSE. The "
            "corpus and the index are on this machine; the answers are "
            "written by Google Gemini."
        ),
    )
    parser.add_argument("--root", help="project root (defaults to the package's parent)")
    parser.add_argument("--llm", help="llm provider: auto|gemini|extractive")
    parser.add_argument("--embedding", help="embedding backend: auto|fastembed|hash")
    parser.add_argument("--verbose", action="store_true", help="chatty output")

    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest", help="build the index from the corpus directory")
    ingest.add_argument("--dir", help="corpus directory (default: <root>/corpus)")
    ingest.set_defaults(func=cmd_ingest)

    search = sub.add_parser("search", help="show retrieved passages")
    search.add_argument("query")
    search.add_argument("--top-k", type=int, default=6)
    search.add_argument("--explain", action="store_true", help="show BM25 term contributions")
    search.set_defaults(func=cmd_search)

    ask = sub.add_parser("ask", help="ask a question")
    ask.add_argument("question", nargs="+")
    ask.add_argument("--json", action="store_true", help="print the full result as JSON")
    ask.set_defaults(func=cmd_ask)

    chat = sub.add_parser("chat", help="interactive question loop")
    chat.add_argument("--top-k", type=int, default=6)
    chat.set_defaults(func=cmd_chat)

    evaluate = sub.add_parser(
        "eval",
        help="run the benchmark",
        description=(
            "Run the 160-question benchmark. Use --start/--limit to run it in "
            "slices, and pin the backend with --llm gemini: the 'auto' chain "
            "resolves once at the start, so a slice that begins while the "
            "model server is down is answered by the deterministic fallback "
            "and looks like a clean run. The command exits non-zero when the "
            "run had system errors or mixed backends."
        ),
    )
    evaluate.add_argument("--questions", help="benchmark file (default: the built-in set)")
    evaluate.add_argument("--limit", type=int, default=0, help="only run the first N questions")
    evaluate.add_argument("--start", type=int, default=0,
                          help="skip the first N questions (for running the set in slices)")
    evaluate.add_argument("--output", help="write the JSON report here")
    evaluate.add_argument("--workers", type=int, default=1,
                          help="run questions concurrently (default 1)")
    evaluate.add_argument("--verbose", action="store_true")
    evaluate.set_defaults(func=cmd_eval)

    serve = sub.add_parser("serve", help="start the local API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8077)
    serve.add_argument("--open", action="store_true", help="open the browser when it is up")
    serve.set_defaults(func=cmd_serve)

    web = sub.add_parser("web", help="open the chat interface in the browser")
    web.add_argument("--host", default="127.0.0.1")
    web.add_argument("--port", type=int, default=8077)
    web.set_defaults(func=cmd_web)

    stop = sub.add_parser(
        "stop",
        help="stop a CAMPUS.PU service that is still running",
        description=(
            "Closing the console window stops the service on its own.  This "
            "command stops one that was left behind -- started in the "
            "background, or from a window that has already gone -- so that "
            "the port is free again."
        ),
    )
    stop.set_defaults(func=cmd_stop)

    status = sub.add_parser("status", help="show what is installed and indexed")
    status.set_defaults(func=cmd_status)

    add = sub.add_parser(
        "add",
        help="teach it a document (PDF, DOCX, TXT, MD, HTML, CSV)",
    )
    add.add_argument("path", help="the file to add")
    add.add_argument("--title", default="", help="what to call it")
    add.add_argument("--source", default="", help="where it came from, for the citation")
    add.add_argument("--notes", default="", help="anything else worth recording")
    add.set_defaults(func=cmd_add)

    correct = sub.add_parser(
        "correct",
        help="teach it an answer it got wrong",
    )
    correct.add_argument("question", help="the question that was answered wrongly")
    correct.add_argument("--answer", required=True, help="the right answer")
    correct.add_argument("--source", default="", help="where the right answer comes from")
    correct.add_argument("--wrong", default="", help="what it said instead")
    correct.set_defaults(func=cmd_correct)

    teach = sub.add_parser(
        "teach",
        help="list everything you have taught it",
    )
    teach.set_defaults(func=cmd_teach)

    question = sub.add_parser(
        "question",
        help="teach it a hand-written question and answer",
    )
    question.add_argument("question", help="the question")
    question.add_argument("--answer", required=True, help="the answer")
    question.add_argument("--source", default="", help="where it comes from")
    question.set_defaults(func=cmd_question)

    doctor = sub.add_parser(
        "doctor", help="check the environment and prove the assistant answers"
    )
    doctor.set_defaults(func=cmd_doctor)

    return parser


def main(argv: list[str] | None = None) -> int:
    ensure_ascii_stream()
    parser = build_parser()
    args = parser.parse_args(argv)

    overrides: dict = {}
    if args.root:
        overrides["root"] = Path(args.root).resolve()
    if args.llm:
        overrides["llm_provider"] = args.llm
    if args.embedding:
        overrides["embedding_backend"] = args.embedding
    if args.verbose:
        overrides["verbose"] = True

    settings = Settings.from_env(**overrides)
    settings.ensure_dirs()

    # The key the student saved in the interface belongs to this
    # installation, not to the shell it happens to be run from.  Without
    # this the doctor would report "no API key" while the service is
    # answering with Gemini, and `campus-pu ask` would fall back to the
    # offline answerer for no reason at all.
    try:
        from . import llm_settings

        llm_settings.apply(settings)
    except Exception:  # noqa: BLE001 - a missing key is not a broken command
        pass

    return int(args.func(args, settings) or 0)


if __name__ == "__main__":
    sys.exit(main())
