/* CAMPUS.PU — the chat client.
 *
 * No framework and no build step: the assistant has to work with the
 * network off, so everything it needs is in this folder and in the
 * Python next to it.
 *
 * The shape of it:
 *
 *   1. the question goes to /chat as a server-sent event stream;
 *   2. the retrieval runs, and the sources arrive *before* the answer,
 *      so the student can see what the assistant is reading while it
 *      writes;
 *   3. the answer arrives token by token;
 *   4. the citations are checked server-side and arrive with the end.
 */

(function () {
  "use strict";

  // ── state ────────────────────────────────────────────────
  var state = {
    sessionId: "",
    busy: false,
    queuedQuestions: [],    // the next turns, asked in order after the active one
    abort: null,            // stops the answer that is on its way
    abortSession: "",       // the chat that answer belongs to
    deleted: {},            // the chats that were deleted, by id
    conversations: [],      // {id, title, at}
    sources: [],            // sources of the turn being rendered
    weak: {},               // label -> true, when the citation is weak
    supplied: {},           // label -> true, when the source is not official
    personal: {},           // label -> true, when the source is the student's own record
    modeLabel: "",          // which backend is answering
    modeKind: "",
    lastSpeech: "",         // the last answer, as it should be spoken
    user: null,             // the signed-in account, or null
    connectors: {},         // connector name -> {connected, ...}
    links: {},              // Meet, Zoom, Classroom, SIMS
    personalNotes: [],      // connection notes from the last turn
    commands: [],           // the things the student can tell PUPA to do
    tips: [],               // what she can answer, said now and then
    tipIndex: 0,            // which of them she says next
    greeted: false,         // whether she has already said hello today
    opened: false,          // whether the opening has already happened
    accessNeeded: false     // whether the service is behind a password
  };

  // ── elements ─────────────────────────────────────────────
  var el = {
    app: document.getElementById("app"),
    thread: document.getElementById("thread"),
    welcome: document.getElementById("welcome"),
    suggestions: document.getElementById("suggestions"),
    composer: document.getElementById("composer"),
    input: document.getElementById("input"),
    send: document.getElementById("send"),
    queueStatus: document.getElementById("queueStatus"),
    jump: document.getElementById("jumpPill"),
    micBtn: document.getElementById("micBtn"),
    speakBtn: document.getElementById("speakBtn"),
    langBtn: document.getElementById("langBtn"),
    newChat: document.getElementById("newChat"),
    history: document.getElementById("history"),
    corpusStat: document.getElementById("corpusStat"),
    liveBar: document.getElementById("liveBar"),
    liveDot: document.getElementById("liveDot"),
    liveText: document.getElementById("liveText"),
    statusPill: document.getElementById("statusPill"),
    drawer: document.getElementById("drawer"),
    drawerTitle: document.getElementById("drawerTitle"),
    drawerKicker: document.getElementById("drawerKicker"),
    drawerBody: document.getElementById("drawerBody"),
    drawerClose: document.getElementById("drawerClose"),
    scrim: document.getElementById("scrim"),
    sidebar: document.getElementById("sidebar"),
    menuBtn: document.getElementById("menuBtn"),
    sidebarClose: document.getElementById("sidebarClose"),
    teachBtn: document.getElementById("teachBtn"),
    teachItBtn: document.getElementById("teachItBtn"),
    accountBtn: document.getElementById("accountBtn"),
    sidebarAccount: document.getElementById("sidebarAccount"),
    sidebarName: document.getElementById("sidebarName"),
    sidebarRole: document.getElementById("sidebarRole"),
    sidebarAvatar: document.getElementById("sidebarAvatar"),
    personalStrip: document.getElementById("personalStrip"),
    personalChips: document.getElementById("personalChips"),
    pupa: document.getElementById("pupa"),
    pupaStage: document.getElementById("pupaStage"),
    pupaBubble: document.getElementById("pupaBubble"),
    pupaBubbleText: document.getElementById("pupaBubbleText"),
    pupaBadge: document.getElementById("pupaBadge"),
    main: document.querySelector(".main"),
    pupaFloor: document.getElementById("pupaFloor"),
    pupaPointer: document.getElementById("pupaPointer"),
    palette: document.getElementById("palette"),
    paletteChips: document.getElementById("paletteChips"),
    pupaBtn: document.getElementById("pupaBtn"),
    gate: document.getElementById("gate"),
    gateForm: document.getElementById("gateForm"),
    accessGate: document.getElementById("accessGate"),
    accessForm: document.getElementById("accessForm"),
    capabilityGroups: document.getElementById("capabilityGroups"),
    composerWrap: document.querySelector(".composer-wrap")
  };

  // ── small helpers ───────────────────────────────────────
  function uid() {
    return "s-" + Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
  }

  function escapeHtml(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  // Does the reply already carry this note?

  // The model is shown the record's own note and often repeats it, so
  // the answer and the "Your connections" box said the same sentence
  // twice: "The exam page of your SIMS could not be read (nothing was
  // found there)."  A reply that repeats itself reads as a fault in
  // the reply.

  // The whole note counts, and so does the note without the bracketed
  // reason: a model that repeats a note usually repeats the sentence
  // and drops the parenthesis.  This is the same rule the answerer
  // keeps in Python, so the page and the payload agree.
  function theNoteIsAlreadySaid(note, text) {
    function plain(value) {
      return String(value == null ? "" : value)
        .toLowerCase()
        .replace(/\([^)]*\)/g, " ")
        .replace(/[^a-z0-9 ]+/g, " ")
        .replace(/\s+/g, " ")
        .trim();
    }
    var said = plain(text);
    if (!said) return false;
    var whole = plain(note);
    if (whole && said.indexOf(whole) >= 0) return true;
    var core = plain(String(note == null ? "" : note).split("(")[0]);
    return !!core && said.indexOf(core) >= 0;
  }
  function elFrom(tag, cls, html) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (html != null) node.innerHTML = html;
    return node;
  }

  // The thread is pinned to the bottom only while the student is
  // already there. A reader who has scrolled up to re-read an earlier
  // answer is not yanked back down every 60 ms by the token arriving
  // under them -- that is the difference between a transcript you can
  // read and one that fights you. The jump pill says where the new
  // text is and takes you there in one click.
  function nearBottom() {
    var node = el.thread;
    return node.scrollHeight - node.scrollTop - node.clientHeight < 80;
  }

  function scrollToEnd(force) {
    if (!force && !nearBottom()) {
      showJumpPill();
      return;
    }
    el.thread.scrollTop = el.thread.scrollHeight;
    hideJumpPill();
  }

  function showJumpPill() {
    if (el.jump && el.jump.parentNode) el.jump.hidden = false;
  }

  function hideJumpPill() {
    if (el.jump && el.jump.parentNode) el.jump.hidden = true;
  }

  // ── PUPA ───────────────────────────────────────────────────
  //
  // The cat is the thing that talks.  She has a pose for every state
  // the assistant is in and a line for every answer.
  //
  // She is a cat on a desk, and a cat keeps to the edges.  The
  // conversation column is 780px wide and centred in the main column,
  // so the margins beside it and the floor below it are empty.  She
  // walks on those and on nothing else: the floor is a real band in
  // the page, kept free on purpose, and the margins are the space the
  // column does not use.  When an answer arrives she walks to the
  // edge nearest that answer and points at it.
  //
  // She wears what she is doing.  A teacher has a coat and glasses, an
  // engineer has a hard hat and a spanner, an accountant has a visor
  // and a calculator, a librarian has a waistcoat and a book, and an
  // ordinary day is a collar and a bell.
  var pupa = {
    states: [
      "idle", "walking", "thinking", "searching", "reading", "talking",
      "happy", "licking", "sitting", "sleeping", "dancing", "waving",
      "jumping", "pointing", "curious", "sleepy", "proud", "surprised",
      "playful", "stretch", "held", "shake", "petted"
    ],
    costumes: [
      "everyday", "teacher", "engineer", "accountant", "librarian",
      "reader", "welcome", "sweater", "raincoat", "nightcap"
    ],
    bubbleTimer: null,
    moveTimer: null,
    idleTimer: null,
    lickTimer: null,
    sitTimer: null,
    sleepTimer: null,
    moodTimer: null,
    pointTimer: null,
    // What she is doing at this moment, and whether she is on her way
    // somewhere.  Both are read by the idle roll, so that she does
    // not sit down in the middle of a walk.
    state: "idle",
    walking: false,
    // Which walk is the current one.  A walk that has been stopped
    // does not get to finish: it finds that the number has moved on.
    walkToken: 0,
    // A thank you that is waiting for her to stop pointing.
    lickLater: false,
    // What she last decided, and why.  It is written into a data
    // attribute on her button, so that anybody looking at the page
    // can see it without reading the script.
    note: "",
    costume: "everyday",
    work: "everyday",
    // Her size on the screen, in pixels.  The script and the stylesheet
    // agree on this number, and everything else is worked out from it.
    width: 78,
    height: 132,
    // Where the pointer comes out of her paw, as an offset from the
    // corner of her box.  It is the raised paw, because the pointer
    // only comes out when she is pointing.
    pawX: 71,
    pawY: 70,
    // Where she is, in pixels from the top left of the window.
    x: 0,
    y: 0,
    // The lanes she is allowed to walk on, filled in by measure().
    lanes: { floor: null, left: null, right: null },
    // The answer she is pointing at, if any.
    pointing: null,
    facing: "right",
    dragging: false,
    // Being petted.  A stroke is a short movement of the mouse over
    // her, and a few strokes together are a cat being petted.
    petLast: null,
    petDistance: 0,
    petStrokes: 0,
    petTimer: null,
    // Where she is looking.  The gaze is put on the page once a frame
    // and not once a mouse move.
    gazeFrame: null,
    gazePending: null,

    init: function () {
      if (!el.pupa) return;
      var self = this;
      el.pupa.addEventListener("click", function () { self.onTap(); });
      el.pupa.addEventListener("pointerdown", function (event) {
        self.onPointerDown(event);
      });
      // She starts in what the day calls for, not in her everyday
      // collar: a cat does not go out in the rain in a shirt.
      this.setCostume(outfitForTheDay());
      this.setState("idle");
      this.layout();
      // She starts at the left end of her floor, the way a cat that has
      // just walked into a room stands.
      if (this.lanes.floor) {
        this.x = this.lanes.floor.x0;
        this.y = this.lanes.floor.y;
      }
      // The first placement is not a walk.  She is already standing
      // where she belongs, and transitioning her there would have her
      // sliding across the sidebar -- through the conversation list --
      // for two seconds after every page load.
      el.pupa.style.transition = "none";
      this.place();
      window.requestAnimationFrame(function () {
        el.pupa.style.transition = "";
      });
      // She does not greet herself here.  What she says first depends
      // on whether there is an account, and that is only known when the
      // account has been read.
      this.scheduleWalk(4600);
      window.addEventListener("resize", function () { self.layout(); self.place(); });
      // And the room moves without the window moving: the welcome
      // screen is drawn, the student's own chips are added, an answer
      // arrives and the conversation grows.  Each of those moves the
      // floor under her feet, so she is told about it and put back on
      // it.  A walk in progress is left alone: it measures the room
      // when it starts.
      if (window.ResizeObserver) {
        var watcher = new ResizeObserver(function () {
          if (self.walking) return;
          self.layout();
          // The move is instant: she is standing where she belongs
          // when the next frame is drawn, and not on her way there.
          el.pupa.style.transition = "none";
          self.place();
          window.requestAnimationFrame(function () {
            el.pupa.style.transition = "";
          });
        });
        if (el.pupaFloor) watcher.observe(el.pupaFloor);
        if (el.thread) watcher.observe(el.thread);
      }
      // When the conversation scrolls under her, the pointer follows
      // the answer it is pointing at.
      if (el.thread) {
        el.thread.addEventListener("scroll", function () { self.aim(); });
      }
      // She watches the mouse.  A cat watches the thing that is
      // moving, and it is the eyes that move: a head that turns with
      // the mouse looks like a puppet.
      document.addEventListener("pointermove", function (event) {
        self.onGazeMove(event);
      });
      // And a mouse over her is a hand on her: she can be petted.
      if (el.pupa) {
        el.pupa.addEventListener("pointermove", function (event) {
          self.onPointerMove(event);
        });
        el.pupa.addEventListener("pointerleave", function () {
          self.petLast = null;
        });
      }
      // A cat that is left alone goes to sleep, and wakes up when you
      // come back.  So does this one.
      document.addEventListener("visibilitychange", function () {
        if (document.hidden) {
          if (self.isFree()) self.setState("sleeping");
          return;
        }
        if (self.state === "sleeping") {
          self.setState("stretch");
          self.say("I was dozing. Hello.", 3000);
          setTimeout(function () {
            if (self.state === "stretch") self.setState("idle");
          }, 2400);
        }
      });
    },

    setState: function (name) {
      if (!el.pupa) return;
      this.state = name;
      if (name !== "sitting" && this.sitTimer) {
        clearTimeout(this.sitTimer);
        this.sitTimer = null;
      }
      if (name !== "licking" && this.lickTimer) {
        clearTimeout(this.lickTimer);
        this.lickTimer = null;
      }
      if (name !== "sleeping" && this.sleepTimer) {
        clearTimeout(this.sleepTimer);
        this.sleepTimer = null;
      }
      if (name !== "happy" && this.moodTimer) {
        clearTimeout(this.moodTimer);
        this.moodTimer = null;
      }
      // The nagging stops the moment she is not being carried, whichever
      // way that came about -- put down, put down by somebody else, or
      // a state that is not being carried at all.
      if (name !== "held" && this.heldTimer) {
        clearInterval(this.heldTimer);
        this.heldTimer = null;
      }
      // A happy cat does not stay happy for ever.  When the moment is
      // over she goes back to being idle, so that she is herself
      // again and the idle roll can start.
      if (name === "happy") {
        var self = this;
        if (this.moodTimer) clearTimeout(this.moodTimer);
        this.moodTimer = setTimeout(function () {
          self.moodTimer = null;
          if (self.state === "happy") self.setState("idle");
        }, 4200);
      }
      this.states.forEach(function (one) {
        el.pupa.classList.remove("is-" + one);
      });
      el.pupa.classList.add("is-" + name);
      // The pointer only shows while she is pointing, so that it is
      // never left hanging in the air over an old answer.
      if (name !== "pointing" && el.pupaPointer) {
        el.pupaPointer.classList.remove("on");
      }
    },

    // The clothes.  The letter on the badge says what she is doing
    // this minute, so the change is not a change of colour that nobody
    // notices.
    setCostume: function (name) {
      if (!el.pupa) return;
      this.costumes.forEach(function (one) {
        el.pupa.classList.remove("is-" + one);
      });
      el.pupa.classList.add("is-" + name);
      this.costume = name;
      // She has two bodies, and the badge is on both of them, so the
      // letter is put on every one of them.
      var letter = {
        everyday: "",
        welcome: "",
        teacher: "T",
        engineer: "E",
        accountant: "A",
        librarian: "L",
        reader: "R",
        sweater: "",
        raincoat: "",
        nightcap: ""
      }[name] || "";
      if (el.pupa) {
        var letters = el.pupa.querySelectorAll(".cat-badge-letter");
        for (var i = 0; i < letters.length; i++) letters[i].textContent = letter;
      }
    },

    say: function (text, ms) {
      if (!el.pupaBubble || !el.pupaBubbleText) return;
      el.pupaBubbleText.textContent = text;
      el.pupaBubble.classList.add("on");
      var self = this;
      this.positionBubble();
      if (this.bubbleTimer) clearTimeout(this.bubbleTimer);
      this.bubbleTimer = setTimeout(function () {
        el.pupaBubble.classList.remove("on");
      }, ms || 3400);
    },

    // A cat that has been picked up and wants to get out does not say it
    // once and then stop.  She keeps at it, and she says it in the
    // bubble, because that is where the student is looking.  The lines
    // repeat because she is **relentless**, and because the second time
    // a cat says "put me down" she means it more than the first time.
    nagAboutBeingHeld: function () {
      var self = this;
      if (this.heldTimer) clearInterval(this.heldTimer);
      var lines = [
        "I am being carried. Say nothing.",
        "Put me down.",
        "Put me down.",
        "I want down.",
        "Down. Now.",
        "Put me down.",
        "I am being carried. Say nothing."
      ];
      var index = 0;
      this.say(lines[0], 2400);
      this.heldTimer = setInterval(function () {
        index = (index + 1) % lines.length;
        self.say(lines[index], 2400);
      }, 2300);
    },

    // And she stops when she is put down.
    stopNag: function () {
      if (this.heldTimer) {
        clearInterval(this.heldTimer);
        this.heldTimer = null;
      }
    },

    // The bubble sits above the cat and points at her.  It is kept on
    // the screen: a bubble that hangs off the edge of the window when
    // she walks to the left is a bubble nobody can read.
    positionBubble: function () {
      if (!el.pupaBubble || !el.pupaStage || !el.pupa) return;
      var bubble = el.pupaBubble;
      var width = bubble.offsetWidth || 200;
      var height = bubble.offsetHeight || 40;
      var catWidth = el.pupa.offsetWidth || this.width;
      var catHeight = el.pupa.offsetHeight || this.height;
      var catLeft = el.pupa.offsetLeft || 10;
      var catTop = el.pupa.offsetTop || 10;
      var centre = catLeft + catWidth / 2;
      var max = Math.max(0, el.pupaStage.clientWidth - width);
      var left = Math.max(0, Math.min(max, centre - width / 2));
      bubble.style.left = left + "px";
      // Above her head if there is room for it, below her if there is
      // not -- she is free on the whole screen, and the top of the
      // window is a place she can be.
      var above = catTop - height - 10;
      // Which side of the cat the bubble is on: the tail points at her
      // either way, and a tail pointing the wrong way points at
      // nothing.
      bubble.classList.toggle("below", above < 6);
      var top = above >= 6 ? above : catTop + catHeight + 10;
      var highest = Math.max(6, el.pupaStage.clientHeight - height - 6);
      bubble.style.top = Math.max(6, Math.min(highest, top)) + "px";
      var tail = Math.round(Math.max(10, Math.min(width - 10, centre - left)));
      bubble.style.setProperty("--tail-x", tail + "px");
    },

    // ── the lanes ──────────────────────────────────────────────
    //
    // There are three of them.  The floor is the **edge of the
    // composer**: there is no band of empty page under the conversation
    // any more, because a student with a dark screen saw that band as a
    // black box under the chat.  The conversation runs down to the input
    // and the cat stands on the line between them, in the margin beside
    // it.  The two margins are the space beside the 780px column, and
    // they are only lanes when the window is wide enough for her to
    // stand in one without touching a word.

    measure: function () {
      var lanes = { floor: null, left: null, right: null };
      var main = el.main;
      if (!main) return lanes;
      var mr = main.getBoundingClientRect();

      // The cat needs a corner of her own.  When the window is wide
      // enough, the margin beside the conversation is that corner and
      // nothing moves.  When it is not, the conversation is given a
      // little more room on the left, and the corner is what that makes.
      var colW = Math.min(780, mr.width);
      var margin = (mr.width - colW) / 2;
      var tight = margin < this.width + 12;
      if (el.app) el.app.classList.toggle("tight", tight);
      if (tight) {
        // The corner has been made; the room it was made of is read
        // again, because the class changed the layout under our feet.
        mr = main.getBoundingClientRect();
        margin = (mr.width - colW) / 2;
      }

      // The floor: the edge of the composer, where the conversation ends
      // and the input begins.
      //
      // **She stands on it, so it is her feet and not her head.**  Her y
      // is the top of her box, so the line she stands on is that much
      // higher up.  A cat whose head was on the line would have her
      // whole body below the chat box -- and the chat box is the one
      // thing she must never be under.
      var floorTop = mr.bottom - 132;
      if (el.pupaFloor) {
        floorTop = el.pupaFloor.getBoundingClientRect().top;
      }
      var floorY = floorTop - this.height;

      // The conversation column: 780px, centred in the main column.
      var colLeft = mr.left + margin + (tight ? 48 : 0);
      var colRight = colLeft + colW;

      // The margins run from under the bar at the top down to the
      // floor, where the two lanes meet.
      var top = mr.top;
      var bar = document.querySelector(".topbar");
      if (bar) top = bar.getBoundingClientRect().bottom;
      top = Math.min(top + 8, floorY);

      lanes.floor = {
        y: floorY,
        x0: mr.left + 6,
        x1: Math.max(mr.left + 6, mr.right - 6 - this.width)
      };
      if (colLeft - mr.left >= this.width + 12) {
        lanes.left = { x: colLeft - this.width - 6, y0: top, y1: floorY };
      }
      if (mr.right - colRight >= this.width + 12) {
        lanes.right = { x: colRight + 6, y0: top, y1: floorY };
      }
      return lanes;
    },

    layout: function () {
      if (!el.pupa) return;
      this.lanes = this.measure();
      // If she was left somewhere that is not a lane, she is put back
      // on one.
      var home = this.clampToLanes(this.x, this.y);
      this.x = home.x;
      this.y = home.y;
    },

    // The nearest place on any lane.  A point that is not on a lane is
    // not a place she can be.
    clampToLanes: function (x, y) {
      var L = this.lanes;
      var best = null;
      function consider(px, py) {
        var d = Math.abs(px - x) + Math.abs(py - y);
        if (!best || d < best.d) best = { x: px, y: py, d: d };
      }
      if (L.floor) {
        consider(
          Math.max(L.floor.x0, Math.min(L.floor.x1, x)),
          L.floor.y
        );
      }
      if (L.left) {
        consider(L.left.x, Math.max(L.left.y0, Math.min(L.left.y1, y)));
      }
      if (L.right) {
        consider(L.right.x, Math.max(L.right.y0, Math.min(L.right.y1, y)));
      }
      return best ? { x: best.x, y: best.y } : { x: x, y: y };
    },

    // Is this point on one of her lanes?  A point that is already on a
    // lane is left exactly where it is; one that is not is pulled onto
    // the nearest lane.
    onLane: function (x, y) {
      var L = this.lanes;
      if (L.floor && Math.abs(y - L.floor.y) < 3 &&
          x >= L.floor.x0 - 1 && x <= L.floor.x1 + 1) return true;
      if (L.left && Math.abs(x - L.left.x) < 3 &&
          y >= L.left.y0 - 1 && y <= L.left.y1 + 1) return true;
      if (L.right && Math.abs(x - L.right.x) < 3 &&
          y >= L.right.y0 - 1 && y <= L.right.y1 + 1) return true;
      return false;
    },

    // Which lane a point belongs to.  The floor is checked first,
    // because that is where the lanes meet.
    laneOf: function (x, y) {
      var L = this.lanes;
      if (L.floor && Math.abs(y - L.floor.y) < 3) return "floor";
      if (L.left && Math.abs(x - L.left.x) < 3) return "left";
      if (L.right && Math.abs(x - L.right.x) < 3) return "right";
      return "floor";
    },

    // The points she walks through when she changes lane: the floor
    // and the margins meet at the ends of the floor.
    meeting: function (from, to) {
      var L = this.lanes;
      var points = [];
      if (from === to) return points;
      if (!L.floor) return points;
      var via = [];
      if (from === "left" || to === "left") {
        if (L.left) via.push({ x: L.left.x, y: L.floor.y });
      }
      if (from === "right" || to === "right") {
        if (L.right) via.push({ x: L.right.x, y: L.floor.y });
      }
      if (!via.length && L.floor) via.push({ x: L.floor.x0, y: L.floor.y });
      points = via;
      return points;
    },

    // The middle of the floor, which is where she comes when she is
    // called.
    centre: function () {
      var L = this.lanes.floor;
      if (!L) return { x: this.x, y: this.y };
      return { x: L.x0 + (L.x1 - L.x0) / 2, y: L.y };
    },

    // She goes back to her floor.
    //
    // The opening puts her in the middle of the screen, in her party
    // hat, saying hello.  When that is over she goes back to the band
    // that belongs to her -- the strip between the conversation and the
    // composer -- because a cat that stands in the middle of the
    // conversation is a cat in front of the words.
    goToTheFloor: function () {
      if (!el.pupa) return 0;
      // The room may have moved, so the floor is read again before she
      // is told where to go: walking to a place that has moved is how a
      // cat ends up standing on a sentence.
      this.layout();
      var L = this.lanes.floor;
      if (!L) return 0;
      var x = Math.max(L.x0, Math.min(L.x1, this.x));
      return this.walkTo(x, L.y, 2.4);
    },

    // ── walking ────────────────────────────────────────────────

    // Put her where she belongs.
    place: function () {
      if (!el.pupa) return;
      el.pupa.style.left = Math.round(this.x) + "px";
      el.pupa.style.top = Math.round(this.y) + "px";
      this.positionBubble();
      this.writeNote();
    },

    // What she is doing, in one line, where the browser can be asked
    // for it.  It is the quickest way to find out why a cat is not
    // doing what she was told to do.
    writeNote: function () {
      if (!el.pupa) return;
      var L = this.lanes;
      var note = {
        state: this.state,
        x: Math.round(this.x),
        y: Math.round(this.y),
        floor: L.floor
          ? [Math.round(L.floor.x0), Math.round(L.floor.x1),
             Math.round(L.floor.y + this.height)]
          : null,
        left: L.left ? Math.round(L.left.x) : null,
        right: L.right ? Math.round(L.right.x) : null,
        pointing: !!this.pointing,
        walking: this.walking,
        why: this.note,
        box: this.box(),
        palette: this.boxOf(document.getElementById("palette")),
        chips: this.boxOf(document.getElementById("paletteChips")),
        thread: this.boxOf(document.getElementById("thread")),
        floorBox: this.boxOf(document.getElementById("pupaFloor")),
        composer: this.boxOf(document.querySelector(".composer-wrap")),
        personal: this.boxOf(document.getElementById("personalChips"))
      };
      try {
        el.pupa.setAttribute("data-pupa", JSON.stringify(note));
      } catch (e) { /* an old browser, never mind */ }
    },

    // The box of an element, as four numbers, or nothing when there is
    // no element.  It is how a check can ask whether the cat is
    // standing on a word rather than whether she looks like it.
    boxOf: function (node) {
      if (!node) return null;
      var r = node.getBoundingClientRect();
      return [
        Math.round(r.left), Math.round(r.top),
        Math.round(r.right), Math.round(r.bottom)
      ];
    },

    // The cat's own box.
    box: function () {
      if (!el.pupa) return null;
      return this.boxOf(el.pupa);
    },

    // She turns to face where she is going.  A cat does not walk
    // backwards.
    face: function (direction) {
      this.facing = direction;
      if (!el.pupa) return;
      el.pupa.classList.toggle("is-facing-left", direction === "left");
    },

    // How long a step of a given length takes.  A cat covers ground
    // at a steady rate, so the time is the distance.
    pace: function (distance, seconds) {
      if (seconds) return Math.max(0.2, seconds);
      return Math.max(1.1, Math.min(5.0, 0.9 + distance / 85));
    },

    // One straight piece of a walk.
    step: function (x, y, seconds) {
      if (!el.pupa) return 0;
      var dx = x - this.x;
      var dy = y - this.y;
      var distance = Math.sqrt(dx * dx + dy * dy);
      if (distance < 2) return 0;
      var secs = this.pace(distance, seconds);
      if (Math.abs(dx) > 4) this.face(dx < 0 ? "left" : "right");
      el.pupa.style.transitionDuration = secs.toFixed(2) + "s";
      /* pupa-smooth-1 */
      // The stride has to fit the walk.  A walk of one and a half
      // seconds with a stride of a fixed 0.62s stops half a stride
      // later, and that last half stride slides along the floor
      // instead of stepping.  So the stride is set to a whole number
      // of strides inside the walk: she finishes on her feet, both of
      // them, whatever the length of the walk.
      var strides = Math.max(1, Math.round(secs / 0.62));
      el.pupa.style.setProperty(
        "--stride-seconds",
        (secs / strides).toFixed(3) + "s"
      );
      this.x = x;
      this.y = y;
      this.place();
      this.walking = true;
      this.setState("walking");
      return secs;
    },

    // She has learnt something, and she shows it.
    //
    // A student who has just taught PUPA a word should be able to
    // *see* it take: the sparkles, the wide eyes, and a word about
    // what she has learnt.  What was learnt is **told** by the
    // service, not guessed at here, so the page draws the learning
    // rather than inventing one.
    learn: function (what) {
      var kind = (what && what.kind) || "word";
      var phrase = String((what && what.phrase) || "");
      var meaning = String((what && what.meaning) || "");
      this.setState("learning");
      this.say(
        kind === "fact"
          ? "I know that now!"
          : "Got it \u2014 " + phrase + " means " + meaning + ".",
        3600
      );
      var self = this;
      if (this.learnTimer) clearTimeout(this.learnTimer);
      this.learnTimer = setTimeout(function () {
        self.setState("idle");
      }, 3600);
    },

    // A walk: she moves from where she is to where she is going.  The
    // walk is made of straight pieces -- along the lane she is on, and
    // then along the next one -- because a cat that changes direction
    // turns at a corner rather than sliding across the room.  Nothing
    // here teleports and nothing here jumps.
    walkTo: function (x, y, seconds, done) {
      if (!el.pupa) return 0;
      // One walk at a time.  If she is already on her way somewhere,
      // that walk is stopped here: two walks at once fight over the
      // same feet, and the one that finished last would have the
      // last word -- so she would arrive at the answer and then
      // stroll off again.
      this.walkToken += 1;
      var token = this.walkToken;
      if (this.moveTimer) {
        clearTimeout(this.moveTimer);
        this.moveTimer = null;
      }
      this.walking = false;
      // The room may have moved since she was last measured -- a
      // message arrived, the page grew -- so the lanes are read again
      // before she is told where to go.  Walking to a place that has
      // moved is how a cat ends up standing on a sentence.
      this.layout();
      var target = this.onLane(x, y === undefined ? this.y : y)
        ? { x: x, y: y === undefined ? this.y : y }
        : this.clampToLanes(x, y === undefined ? this.y : y);
      var here = this.laneOf(this.x, this.y);
      var there = this.laneOf(target.x, target.y);
      var points = [target];
      if (here !== there) {
        points = this.meeting(here, there).concat([target]);
      }

      // How long the whole walk takes.
      var px = this.x;
      var py = this.y;
      var total = 0;
      for (var i = 0; i < points.length; i++) {
        var dx = points[i].x - px;
        var dy = points[i].y - py;
        total += this.pace(Math.sqrt(dx * dx + dy * dy), seconds);
        px = points[i].x;
        py = points[i].y;
      }

      // And then she walks it.
      var self = this;
      var index = 0;
      function next() {
        // A walk that has been stopped stops here.
        if (token !== self.walkToken) return;
        if (index >= points.length) {
          if (self.moveTimer) clearTimeout(self.moveTimer);
          self.walking = false;
          if (done) {
            done();
          } else {
            self.moveTimer = setTimeout(function () { self.setState("idle"); }, 220);
          }
          return;
        }
        var p = points[index++];
        var secs = self.step(p.x, p.y, seconds);
        if (!secs) {
          // A step of nothing is a walk that never happens: she is
          // already where she was told to go.  There is nothing to
          // wait for, but whatever asked her to come still has to be
          // told.
          if (index >= points.length) {
            self.note = self.note + "; she was already there";
            self.writeNote();
            if (done) done();
          } else {
            self.moveTimer = setTimeout(next, 60);
          }
          return;
        }
        // Every piece of the walk is waited for, the last one as
        // well.  Without this a walk of a single piece never ends,
        // and whatever was waiting for her to arrive never hears
        // about it.
        self.moveTimer = setTimeout(next, secs * 1000);
      }
      next();
      return total;
    },

    // A leap: she goes up and comes down further along the floor.  She
    // only ever jumps when she is told to; she never jumps on her own.
    hopTo: function (x, y, height, seconds) {
      if (!el.pupa) return 0;
      var L = this.lanes.floor;
      var targetX = L
        ? Math.max(L.x0, Math.min(L.x1, x))
        : Math.max(0, x);
      var distance = Math.abs(targetX - this.x);
      var secs = seconds || Math.max(0.9, Math.min(2.4, 0.7 + distance / 160));
      if (Math.abs(targetX - this.x) > 6) {
        this.face(targetX < this.x ? "left" : "right");
      }
      el.pupa.style.setProperty("--hop-seconds", secs.toFixed(2) + "s");
      el.pupa.style.setProperty("--hop-height", Math.round(height || 46) + "px");
      el.pupa.style.transitionDuration = secs.toFixed(2) + "s";
      this.x = targetX;
      if (L) this.y = L.y;
      this.place();
      this.walking = true;
      this.setState("jumping");
      var self = this;
      if (this.moveTimer) clearTimeout(this.moveTimer);
      this.moveTimer = setTimeout(function () {
        self.walking = false;
        self.setState("idle");
      }, secs * 1000);
      return secs;
    },

    // She wanders when nothing else is happening, because a cat that
    // stands still is a picture of a cat.  What she does next is a
    // throw of the die: most of the time she strolls along her lane,
    // and now and then she sits down, cleans a paw, or lies down and
    // goes to sleep.  The roll is here so that the same cat does not
    // do the same thing twice in a row.
    idleAct: function () {
      var roll = Math.random();
      if (roll < 0.46) { this.stroll(); return "walk"; }
      if (roll < 0.68) { this.sit(5000 + Math.random() * 5000); return "sit"; }
      if (roll < 0.86) { this.lick(3000 + Math.random() * 2500); return "lick"; }
      this.sleep(9000 + Math.random() * 9000);
      return "sleep";
    },

    // Sitting down: the hind legs fold under her and she stays put
    // for a while, looking pleased with herself.
    sit: function (ms) {
      if (!el.pupa) return;
      this.setState("sitting");
      var self = this;
      if (this.sitTimer) clearTimeout(this.sitTimer);
      this.sitTimer = setTimeout(function () { self.setState("idle"); }, ms || 6000);
    },

    // Sleep: she folds down, her eye stays shut and the letters come
    // out over her head.  Something that happens wakes her up; the
    // timer is only there in case nothing does.
    sleep: function (ms) {
      if (!el.pupa) return;
      this.setState("sleeping");
      var self = this;
      if (this.sleepTimer) clearTimeout(this.sleepTimer);
      this.sleepTimer = setTimeout(function () { self.setState("idle"); }, ms || 12000);
    },

    scheduleWalk: function (delay) {
      var self = this;
      if (this.idleTimer) clearTimeout(this.idleTimer);
      this.idleTimer = setTimeout(function () {
        // She only does something of her own accord when she is
        // free: not while she is showing you where the answer is,
        // not in the middle of a walk, and not while she is busy
        // with the student's question.
        var wait = 5200 + Math.random() * 6000;
        if (!self.pointing && !self.walking && self.state === "idle") {
          var act = self.idleAct();
          // A cat that has just gone to sleep stays asleep a while.
          if (act === "sleep") wait = 22000 + Math.random() * 12000;
        }
        self.scheduleWalk(wait);
      }, delay || 5200);
    },

    // One stroll along a lane.
    stroll: function () {
      var L = this.lanes;
      var options = [];
      if (L.floor) options.push("floor");
      if (L.left) options.push("left");
      if (L.right) options.push("right");
      if (!options.length) return;
      var name = options[Math.floor(Math.random() * options.length)];
      if (name === "floor") {
        var span = Math.max(20, L.floor.x1 - L.floor.x0);
        this.walkTo(L.floor.x0 + Math.random() * span, L.floor.y);
      } else {
        var lane = L[name];
        var reach = Math.max(20, lane.y1 - lane.y0);
        this.walkTo(lane.x, lane.y0 + Math.random() * reach);
      }
    },

    // ── pointing at the answer ────────────────────────────────

    // The answer has arrived.  She walks to the edge of the
    // conversation nearest that answer and points at it: the pointer
    // comes out of her paw and its tip stops at the edge of the
    // answer, so it shows where the answer is without lying across
    // the words.
    pointAt: function (node) {
      if (!el.pupa || !node) { this.note = "nothing to point at"; return 0; }
      var L = this.lanes;
      var rect = node.getBoundingClientRect();
      if (!rect.width && !rect.height) {
        this.note = "the answer has no size";
        this.writeNote();
        return 0;
      }

      // Which edge?  The margin she is already in, and otherwise the
      // only one there is.  When the window is too narrow for a margin
      // she stands on the floor under the answer instead.
      var side = "";
      if (L.left && L.right) {
        if (Math.abs(this.x - L.right.x) < 3) side = "right";
        else if (Math.abs(this.x - L.left.x) < 3) side = "left";
        else side = this.x < (L.left.x + L.right.x) / 2 ? "left" : "right";
      } else if (L.left) {
        side = "left";
      } else if (L.right) {
        side = "right";
      }

      var targetX;
      var targetY;
      // Which way she will be looking when she gets there.  While
      // she is walking she faces the way she is going; when she
      // arrives she faces the answer.
      var faceTo = "right";
      if (side && L[side]) {
        var lane = L[side];
        // She stands beside the top of the answer, so the pointer
        // aims at its first line.
        var aim = Math.max(lane.y0, Math.min(lane.y1, rect.top + 6));
        targetX = lane.x;
        targetY = aim - this.pawY;
        faceTo = side === "right" ? "left" : "right";
        this.face(faceTo);
      } else if (L.floor) {
        // No room beside the column: she stands on the floor under
        // the answer and points up at it.
        targetX = Math.max(L.floor.x0, Math.min(L.floor.x1, rect.left - 10));
        targetY = L.floor.y;
        faceTo = "right";
        this.face(faceTo);
        this.note = "on the floor at " + Math.round(targetX)
          + ", the answer starts at " + Math.round(rect.left);
      } else {
        this.note = "there is no floor and no margin to walk on";
        this.writeNote();
        return 0;
      }

      this.pointing = node;
      var self = this;
      this.note = this.note + "; walking from " + Math.round(this.x)
        + " to " + Math.round(targetX);
      this.writeNote();
      return this.walkTo(targetX, targetY, null, function () {
        // She is there now, so she turns to face the answer.
        self.face(faceTo);
        self.setState("pointing");
        self.aim();
        // She shows you the answer for a while and then loses
        // interest in it, the way a cat does.
        if (self.pointTimer) clearTimeout(self.pointTimer);
        self.pointTimer = setTimeout(function () {
          self.pointTimer = null;
          self.unpoint();
          if (self.state === "pointing") self.setState("idle");
          // The thank she was going to say waits until she has
          // finished pointing.
          if (self.lickLater) {
            self.lickLater = false;
            self.lick(2600);
          }
        }, 20000);
      });
    },

    // Where the pointer is pointing.  The tip stops at the edge of the
    // answer: the nearest point on that edge to her paw.
    aim: function () {
      var node = this.pointing;
      if (!node || !el.pupaPointer) return;
      var rect = node.getBoundingClientRect();
      // Only the part of the answer that is on the screen.
      var top = Math.max(rect.top, 0);
      var bottom = Math.min(rect.bottom, window.innerHeight);
      if (bottom <= top) {
        this.unpoint();
        return;
      }
      var pawX = this.x + (this.facing === "left" ? this.width - this.pawX : this.pawX);
      var pawY = this.y + this.pawY;
      var tx = Math.max(rect.left, Math.min(rect.right, pawX));
      var ty = Math.max(top, Math.min(bottom, pawY));
      var dx = tx - pawX;
      var dy = ty - pawY;
      var length = Math.sqrt(dx * dx + dy * dy);
      if (length < 14) {
        // She is standing right under the answer, so the nearest
        // point on it is her own paw.  She points at the corner of
        // the answer instead: the tip stops there, and it never
        // lies across the words.
        var corners = [
          { x: rect.left, y: top },
          { x: rect.right, y: top },
          { x: rect.left, y: bottom },
          { x: rect.right, y: bottom }
        ];
        var best = null;
        for (var i = 0; i < corners.length; i++) {
          var cx = corners[i].x - pawX;
          var cy = corners[i].y - pawY;
          var d = Math.sqrt(cx * cx + cy * cy);
          if (!best || d < best.d) best = { x: corners[i].x, y: corners[i].y, d: d };
        }
        tx = best.x;
        ty = best.y;
        dx = tx - pawX;
        dy = ty - pawY;
        length = Math.sqrt(dx * dx + dy * dy);
      }
      if (length < 8) return;
      el.pupaPointer.style.left = Math.round(pawX) + "px";
      el.pupaPointer.style.top = Math.round(pawY) + "px";
      el.pupaPointer.style.width = Math.round(length - 2) + "px";
      el.pupaPointer.style.setProperty(
        "--pointer-angle",
        (Math.atan2(dy, dx) * 180 / Math.PI).toFixed(1) + "deg"
      );
      el.pupaPointer.classList.add("on");
    },

    unpoint: function () {
      this.pointing = null;
      if (this.pointTimer) {
        clearTimeout(this.pointTimer);
        this.pointTimer = null;
      }
      if (el.pupaPointer) el.pupaPointer.classList.remove("on");
    },

    // A cat cleans herself when she has nothing better to do, and when
    // something nice has happened to her.  This is both of those.
    lick: function (ms) {
      var self = this;
      if (!el.pupa) return;
      this.setState("licking");
      if (this.lickTimer) clearTimeout(this.lickTimer);
      this.lickTimer = setTimeout(function () {
        self.setState("idle");
      }, ms || 3200);
    },

    // She can be picked up and put anywhere on the screen.  A click
    // without a drag is a click, not a move.
    onPointerDown: function (event) {
      if (!el.pupa || !el.pupaStage) return;
      var self = this;
      var stage = el.pupaStage;
      var rect = stage.getBoundingClientRect();
      var startX = event.clientX;
      var startY = event.clientY;
      var originX = this.x;
      var originY = this.y;
      var moved = false;
      // How far she is leaning over, and how far she was last time: the
      // lean follows the hand instead of snapping to it.
      var swing = 0;
      this.dragging = true;
      el.pupa.style.transitionDuration = "0s";

      function move(e) {
        var dx = e.clientX - startX;
        var dy = e.clientY - startY;
        if (!moved && Math.abs(dx) + Math.abs(dy) > 4) {
          moved = true;
          // She has been picked up.  A cat that is picked up hangs, and
          // she says so, because she is going to be held for a moment
          // and would like it to be known.
          self.setState("held");
          self.nagAboutBeingHeld();
        }
        if (!moved) return;
        self.x = originX + dx;
        self.y = originY + dy;
        // The lean.  She goes over with the hand that is carrying her
        // and comes back upright when the hand stops, the way a thing
        // hanging from a hand does.
        var wanted = Math.max(-18, Math.min(18, dx * 0.16));
        swing = swing * 0.75 + wanted * 0.25;
        if (el.pupa) {
          el.pupa.style.setProperty("--held-tilt", swing.toFixed(1) + "deg");
        }
        self.place();
      }

      function up() {
        document.removeEventListener("pointermove", move);
        document.removeEventListener("pointerup", up);
        self.dragging = false;
        self.stopNag();
        if (el.pupa) {
          el.pupa.style.setProperty("--held-tilt", "0deg");
        }
        if (moved) {
          // She shakes herself off before she goes anywhere -- a cat
          // that has been carried does that, and it is the whole of
          // what being put down feels like.
          self.setState("shake");
          // She goes back to her own edge, because a cat does not
          // stand on a page of words.
          var home = self.clampToLanes(self.x, self.y);
          self.unpoint();
          self.step(home.x, home.y, 0.9);
          setTimeout(function () { self.setState("idle"); }, 1800);
          self.say("There is where I belong.", 2400);
        }
      }

      document.addEventListener("pointermove", move);
      document.addEventListener("pointerup", up);
      if (event.pointerId !== undefined && el.pupa.setPointerCapture) {
        try { el.pupa.setPointerCapture(event.pointerId); } catch (e) { /* not needed */ }
      }
      event.preventDefault();
    },

    // Is she doing something that must not be interrupted?  A cat in
    // the middle of an answer does not stop to be petted, and a
    // question that is being read is not the moment for a greeting.
    isFree: function () {
      return [
        "idle", "sitting", "happy", "curious", "playful", "sleepy",
        "proud", "surprised", "licking"
      ].indexOf(this.state) >= 0;
    },

    // Where she is looking.
    //
    // The eyes slide a little towards the mouse, and they slide less
    // when the mouse is far away: you do not stare at something across
    // the room.  The whole head is not turned, because a head that
    // turns with the mouse looks like a puppet.
    lookAt: function (clientX, clientY) {
      if (!el.pupa) return;
      var box = el.pupa.getBoundingClientRect();
      var headX = box.left + box.width * 0.5;
      var headY = box.top + box.height * 0.22;
      var dx = clientX - headX;
      var dy = clientY - headY;
      var distance = Math.sqrt(dx * dx + dy * dy) || 1;
      var reach = Math.max(0, Math.min(1, 300 / distance));
      var gx = (dx / distance) * 2.6 * reach;
      var gy = (dy / distance) * 1.8 * reach;
      el.pupa.style.setProperty("--gaze-x", gx.toFixed(2) + "px");
      el.pupa.style.setProperty("--gaze-y", gy.toFixed(2) + "px");
    },

    // The mouse, wherever it is on the page.
    onGazeMove: function (event) {
      this.gazePending = { x: event.clientX, y: event.clientY };
      if (this.gazeFrame) return;
      var self = this;
      this.gazeFrame = window.requestAnimationFrame(function () {
        self.gazeFrame = null;
        if (self.gazePending) self.lookAt(self.gazePending.x, self.gazePending.y);
      });
    },

    // Being petted.
    //
    // A hand does not have to press to pet a cat; it moves over her.
    // So the strokes are counted from the distance the mouse travels
    // while it is over her, and a few strokes together are a cat being
    // petted rather than a mouse passing over a picture.
    onPointerMove: function (event) {
      if (!el.pupa) return;
      if (this.dragging) return;
      // A finger on a screen is a drag, not a stroke.
      if (event.pointerType && event.pointerType !== "mouse") return;
      var last = this.petLast;
      if (!last) {
        this.petLast = { x: event.clientX, y: event.clientY };
        return;
      }
      var dx = event.clientX - last.x;
      var dy = event.clientY - last.y;
      last.x = event.clientX;
      last.y = event.clientY;
      var moved = Math.sqrt(dx * dx + dy * dy);
      if (moved < 0.5) return;
      this.petDistance += moved;
      if (this.petDistance < 22) return;
      this.petDistance = 0;
      this.petStrokes += 1;
      this.pet();
    },

    // Being petted, said in her own words.
    pet: function () {
      if (!el.pupa) return;
      if (this.petStrokes === 1) {
        this.say("Oh. That is the right place.", 2800);
      } else if (this.petStrokes === 5) {
        this.say("Mrrp. Keep going.", 2600);
      }
      if (this.isFree()) this.setState("petted");
      if (this.petTimer) clearTimeout(this.petTimer);
      var self = this;
      this.petTimer = setTimeout(function () {
        self.petTimer = null;
        self.petStrokes = 0;
        if (self.state === "petted") self.setState("idle");
      }, 2800);
    },

    // Where she is looking, in the words of the thing she is looking
    // in.  "Looking in your Google Classroom" says more than "Reading
    // three passages", because the student can see which of their own
    // things she is about to open.
    whereLooking: function () {
      var places = [];
      (state.sources || []).forEach(function (src) {
        if (!src) return;
        var authority = (src.authority || "").toLowerCase();
        if (authority !== "personal") return;
        // The *label* of a personal source is the citation mark -- P1,
        // P2 -- and the *document* is the heading of the passage, which
        // may be a note ("What your record could not say") rather than
        // a place.  The place itself is the section: Google Classroom,
        // Google Calendar, WhatsApp, SIMS, Zoom.
        var place = src.section || "";
        if (!place) return;
        if (places.indexOf(place) < 0) places.push(place);
      });
      if (!places.length) return "Looking in the university's documents\u2026";
      var names = places.map(function (place) {
        return place === "SIMS" ? "your SIMS record" : "your " + place;
      });
      if (names.length === 1) return "Looking in " + names[0] + "\u2026";
      if (names.length === 2) {
        return "Looking in " + names[0] + " and " + names[1] + "\u2026";
      }
      return "Looking in " + names[0] + " and " + (names.length - 1) +
        " other places\u2026";
    },

    onTap: function () {
      if (this.dragging) return;
      // She says hello.  A cat that greets you differently every time
      // is not greeting you -- so it is the same line every time, and
      // it is the line she is here for.
      this.say("Hello, I am PUPA. How can I help you?", 4600);
      // She is pleased to be spoken to, unless she is in the middle of
      // an answer.
      if (this.isFree()) this.setState("happy");
      // She is also the button that opens the commands: a mascot that
      // cannot be asked for anything is a picture of a mascot.
      if (el.palette) el.palette.classList.add("open");
      if (el.paletteChips) {
        try {
          el.paletteChips.scrollIntoView({ block: "nearest", behavior: "smooth" });
        } catch (e) { /* older browsers: the chips are on the screen anyway */ }
      }
    }
  };

  // She is on the window as well, so that a picture script can put her
  // into a mood and take her out of it.  Nothing in the page reads it.
  window.pupa = pupa;

  // The clothes she wears for the weather.
  //
  // Dhaka is cold in December and wet in June, and a cat notices.  So
  // she knits in the winter, wears a raincoat in the monsoon, and
  // puts a nightcap on in the small hours.  This is what she wears
  // when she is doing nothing in particular -- the outfit for the
  // question always wins over the outfit for the day.
  function outfitForTheDay() {
    var now = new Date();
    var month = now.getMonth() + 1;
    var hour = now.getHours();
    if (hour >= 22 || hour < 5) return "nightcap";
    if (month === 12 || month <= 2) return "sweater";
    if (month >= 6 && month <= 9) return "raincoat";
    return "everyday";
  }

  // Which job PUPA is doing.  The outfit follows the question: money
  // puts on the accountant's visor, an explanation puts on the
  // teacher's coat, code and arithmetic put on the engineer's hard
  // hat, and the library puts on a waistcoat.
  function costumeFor(question) {
    var lowered = (question || "").toLowerCase();
    if (/\b(fee|fees|cost|costs|price|payment|waiver|refund|money|budget|scholarship|due)\b/.test(lowered)) {
      return "accountant";
    }
    if (/\b(library|book|books|borrow|journal|handbook|librar|reading room|issue)\b/.test(lowered)) {
      return "librarian";
    }
    if (/\b(code|program|python|java|algorithm|comput|calculat|how much|how many|total|sum|credits?|marks?|percentage)\b/.test(lowered)) {
      return "engineer";
    }
    if (/\b(teach|explain|describe|how do i|how does|why|difference|compare|guide|help me|steps?|procedure)\b/.test(lowered)) {
      return "teacher";
    }
    return "everyday";
  }

  // ── talking to PUPA ─────────────────────────────────────────
  //
  // "@pupa ..." is not a question for the university: it is the
  // student talking to the cat.  She has a few tricks of her own, and
  // anything she cannot do herself she hands to the assistant -- so
  // "@pupa what have I missed" really does look.
  var PUPA_ACTS = [
    { match: /^(come here|come|here|front|over here)\b/, act: "come" },
    { match: /^(dance|dancing|boogie)\b/, act: "dance" },
    { match: /^(sit|sit down)\b/, act: "sit" },
    { match: /^(sleep|go to sleep|rest|nap)\b/, act: "sleep" },
    { match: /^(jump|jump up|hop)\b/, act: "jump" },
    { match: /^(wave|hello|hi|wave hello|greetings)\b/, act: "wave" },
    { match: /^(run|go|run there)\b/, act: "run" },
    { match: /^(stop|wait|stay)\b/, act: "stop" },
    { match: /^(lick|groom|clean yourself|wash)\b/, act: "lick" },
    { match: /^(surprise|surprise me)\b/, act: "surprise" },
    { match: /^(stretch|yawn|stretch out|awake)\b/, act: "stretch" },
    { match: /^(curious|look around|look here)\b/, act: "curious" },
    { match: /^(proud|show off)\b/, act: "proud" },
    { match: /^(shake|shake off|shake yourself|fluff up)\b/, act: "shake" }
  ];

  // A line from the cat, in the thread.
  function addPUPAMessage(text) {
    var wrap = elFrom("div", "msg msg-bot");
    var head = elFrom("div", "bot-head");
    head.appendChild(elFrom("div", "bot-mark pupa-mark", "P"));
    head.appendChild(elFrom("div", "bot-name", "PUPA"));
    head.appendChild(elFrom("div", "bot-tag", "the cat"));
    wrap.appendChild(head);
    var body = elFrom("div", "answer");
    body.innerHTML = renderAnswer(text);
    wrap.appendChild(body);
    el.thread.appendChild(wrap);
    scrollToEnd();
    return body;
  }

  // Does this line ask the cat for something?  Returns true when it
  // did and the thing has been done.
  function pupaAct(text) {
    var trimmed = (text || "").trim();
    if (trimmed.charAt(0) !== "@") return false;
    var rest = trimmed.replace(/^@\s*pupa\b[:,]?\s*/i, "").trim();
    if (!rest) rest = "help";

    if (el.welcome && el.welcome.parentNode) el.welcome.parentNode.removeChild(el.welcome);
    addUserMessage(trimmed);

    // Anything she does not do herself, she hands to the assistant.
    var command = matchCommand(rest);
    if (command) {
      runCommand(command.name, trimmed);
      return true;
    }

    var act = "";
    for (var i = 0; i < PUPA_ACTS.length; i++) {
      if (PUPA_ACTS[i].match.test(rest)) { act = PUPA_ACTS[i].act; break; }
    }

    var reply = "";
    if (act === "come") {
      var middle = pupa.centre();
      pupa.walkTo(middle.x, middle.y);
      reply = "Coming to you.";
      pupa.say("Coming to you.", 2600);
    } else if (act === "dance") {
      pupa.setState("dancing");
      setTimeout(function () { pupa.setState("idle"); }, 4200);
      reply = "Watch this.";
      pupa.say("Watch this.", 2600);
    } else if (act === "sit") {
      pupa.setState("sitting");
      reply = "Sitting down now.";
      pupa.say("Sitting down now.", 2600);
    } else if (act === "sleep") {
      pupa.setState("sleeping");
      reply = "Z z z… wake me when there is a question.";
      pupa.say("Z z z…", 3200);
    } else if (act === "jump") {
      var jumpFloor = pupa.lanes.floor;
      if (jumpFloor) {
        pupa.hopTo(
          jumpFloor.x0 + Math.random() * Math.max(40, jumpFloor.x1 - jumpFloor.x0),
          jumpFloor.y,
          60
        );
      }
      reply = "One leap, one cat.";
      pupa.say("One leap, one cat.", 2600);
    } else if (act === "wave") {
      pupa.setState("waving");
      setTimeout(function () { pupa.setState("idle"); }, 4200);
      reply = "Hello! I am PUPA — drag me anywhere you like.";
      pupa.say("Hello!", 3000);
    } else if (act === "run") {
      var runFloor = pupa.lanes.floor;
      if (runFloor) {
        pupa.walkTo(
          runFloor.x0 + Math.random() * Math.max(40, runFloor.x1 - runFloor.x0),
          runFloor.y,
          2.0
        );
      }
      reply = "Running, then. Catch me if you can.";
      pupa.say("Running!", 2400);
    } else if (act === "stop") {
      pupa.setState("sitting");
      reply = "Stopped.";
      pupa.say("Stopped.", 2200);
    } else if (act === "lick") {
      pupa.lick(3400);
      reply = "A cat has to keep herself tidy.";
      pupa.say("A cat has to keep herself tidy.", 3200);
    } else if (act === "surprise") {
      pollSurprise(true);
      reply = "Watch this.";
      pupa.say("Watch this.", 2600);
    } else if (act === "stretch") {
      pupa.setState("stretch");
      setTimeout(function () { pupa.setState("idle"); }, 2400);
      reply = "A cat has to stretch. Ask me again in a minute.";
      pupa.say("Long stretch. Ah.", 2600);
    } else if (act === "curious") {
      pupa.setState("curious");
      setTimeout(function () { pupa.setState("idle"); }, 3600);
      reply = "Something over there. What is it?";
      pupa.say("What is that?", 2800);
    } else if (act === "proud") {
      pupa.setState("proud");
      setTimeout(function () { pupa.setState("idle"); }, 3400);
      reply = "I am the best reader in this building, and I know it.";
      pupa.say("Obviously.", 2600);
    } else if (act === "shake") {
      pupa.setState("shake");
      setTimeout(function () { pupa.setState("idle"); }, 1600);
      reply = "All settled.";
      pupa.say("All settled.", 2200);
    } else {
      reply = "I do not know that one. Say **@pupa help** and I will tell you "
        + "what I can do — or ask me a question about the university.";
      pupa.say("I do not know that one.", 3400);
    }

    addPUPAMessage(reply);
    return true;
  }

  // ── the commands ───────────────────────────────────────────
  //
  // The things the student can tell PUPA to do.  They are not
  // questions, so they are not answered by the model: the data comes
  // from the account's own connections and the wording is written in
  // the server's code, which is both faster and more exact than asking
  // a language model to describe a list of due dates.
  //
  // The phrases live on the server, and the page keeps the copy it was
  // given, so the two cannot disagree about what the commands are.

  //: The words a student puts around a request without changing it.
  var FILLER = {
    so: 1, far: 1, now: 1, please: 1, again: 1, right: 1, for: 1, me: 1,
    all: 1, up: 1, to: 1, date: 1, everything: 1, just: 1, only: 1,
    still: 1, yet: 1, much: 1, many: 1
  };

  function onlyFiller(text) {
    var words = (text || "").trim().split(/\s+/).filter(Boolean);
    if (!words.length) return true;
    for (var i = 0; i < words.length; i++) {
      var word = words[i].replace(/[^a-z]/g, "");
      if (!word || !FILLER[word]) return false;
    }
    return true;
  }

  function matchCommand(text) {
    var lowered = (text || "").trim().toLowerCase();
    if (!lowered) return null;
    // The name in front of the request is the student addressing the
    // assistant, not a different question.
    lowered = lowered.replace(/^\s*(pupa|pupa|ultron|hey|ok|okay|please)\b[:,]?\s*/, "");
    lowered = lowered.replace(/[.?!]+$/, "").trim();
    if (!lowered) return null;

    var i, j, k;
    for (i = 0; i < state.commands.length; i++) {
      var one = state.commands[i];
      if (lowered === one.name) return one;
      if (one.phrases.indexOf(lowered) >= 0) return one;
    }
    // A phrase inside the line is still the same request, as long as
    // the rest of the line is only the words a student puts around a
    // request ("so far", "right now").  A line with a subject of its
    // own -- "my assignments for CSE401" -- is a question, and it goes
    // to the assistant.
    for (j = 0; j < state.commands.length; j++) {
      var cmd = state.commands[j];
      for (k = 0; k < cmd.phrases.length; k++) {
        var phrase = cmd.phrases[k];
        if (phrase.length <= 6) continue;
        var at = lowered.indexOf(phrase);
        if (at < 0) continue;
        var before = lowered.slice(0, at).trim();
        var after = lowered.slice(at + phrase.length).trim();
        if (!before && onlyFiller(after)) return cmd;
      }
    }
    // A command that is asked **about** something -- "everything about
    // CSE401" -- is a command even when there are words in front of
    // it, as long as the line names the thing it is about.  A line
    // that names nothing in particular -- "everything about my
    // assignments" -- is a question, and it goes to the assistant.
    for (j = 0; j < state.commands.length; j++) {
      var about = state.commands[j];
      if (!about.takes_subject) continue;
      if (!whatIsItAbout(lowered)) continue;
      for (k = 0; k < about.phrases.length; k++) {
        var said = about.phrases[k];
        if (said.length <= 6) continue;
        if (lowered.indexOf(said) >= 0) return about;
      }
    }
    return null;
  }

  // The course a line is about, the way a student writes one: "CSE401",
  // "cse 401", "CSE-401".  The letters are three and the number is
  // three, because that is how the university writes a course, and an
  // ordinary word with a number after it -- "the 401 room" -- is not a
  // course.  The service reads the code the same way.
  var COURSE_CODE = /(?<![A-Za-z])([A-Za-z]{3})\s*[-.]?\s*(\d{3})(?![0-9])/g;
  var NOT_A_COURSE = {
    the: 1, a: 1, an: 1, my: 1, me: 1, i: 1, about: 1, please: 1,
    remind: 1, that: 1, this: 1, it: 1, of: 1, to: 1, and: 1, for: 1, on: 1
  };
  function whatIsItAbout(text) {
    var line = text || "";
    var found;
    COURSE_CODE.lastIndex = 0;
    while ((found = COURSE_CODE.exec(line)) !== null) {
      if (!NOT_A_COURSE[found[1].toLowerCase()]) {
        return (found[1] + found[2]).toUpperCase();
      }
    }
    return "";
  }

  function renderPalette() {
    if (!el.paletteChips) return;
    el.paletteChips.innerHTML = "";
    state.commands.forEach(function (command) {
      var chip = elFrom("button", "palette-chip", escapeHtml(command.button));
      chip.type = "button";
      chip.title = command.description;
      chip.setAttribute("data-command", command.name);
      chip.addEventListener("click", function () {
        askForNotifications();
        runCommand(command.name, command.title);
      });
      el.paletteChips.appendChild(chip);
    });
    markTheEdges();
  }

  // The row of chips is one line that slides sideways, and the edge of
  // the row fades when there is more of the row that way -- so that a
  // chip fading out says "there is more" and not "this is broken".
  function markTheEdges() {
    var row = el.paletteChips;
    if (!row) return;
    var more = row.scrollWidth - row.clientWidth;
    row.classList.toggle("more-left", row.scrollLeft > 4);
    row.classList.toggle("more-right", more > 4 && row.scrollLeft < more - 4);
  }

  // The chips under the box are built by the server from the student's
  // own record, so they change: the classroom with open work in it, the
  // group that said something, the tools that work on their record, and
  // a pool of university questions that moves round.
  //
  // The row that is in the page at the start is the fixed one, and it is
  // left alone until the server has something better to say -- a
  // visitor who is not signed in still sees something to click.
  function loadSuggestions(sessionId) {
    if (!el.suggestions) return;
    // The chat the student is in is named, so that the chips can
    // follow it: the questions that come next are about the answer
    // that has just been given.
    var wanted = sessionId || state.sessionId || "";
    var url = "/api/suggestions?session_id=" + encodeURIComponent(wanted);
    fetch(url, { headers: { Accept: "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        // A student can open another chat while the chips are on
        // their way, and the chips of a chat they have left must not
        // be put on top of the chat they are in.
        if ((state.sessionId || "") !== wanted) return;
        var chips = data.chips || [];
        if (!chips.length) return;
        el.suggestions.innerHTML = "";
        chips.forEach(function (chip) {
          var button = elFrom("button", "suggestion");
          button.setAttribute("data-q", chip.question || "");
          button.innerHTML =
            '<svg class="s-icon" viewBox="0 0 24 24" width="18" height="18" fill="none" ' +
            'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" ' +
            'stroke-linejoin="round" aria-hidden="true">' +
            '<path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1' +
            'M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1"/><circle cx="12" cy="12" r="3"/></svg>' +
            '<span class="s-title"></span><span class="s-sub"></span>';
          button.querySelector(".s-title").textContent = chip.title || "";
          button.querySelector(".s-sub").textContent = chip.sub || "";
          el.suggestions.appendChild(button);
        });
        showTheTailoredChips(chips);
      })
      .catch(function () { /* the fixed chips stay */ });
  }

  // The questions the model wrote, in the row under the box.
  //
  // That row is where the student is looking, and until now it held
  // only the commands -- the same for everybody, and always the same.
  // The model's questions are about this student's week, so they go
  // first, and the commands follow.
  function showTheTailoredChips(chips) {
    if (!el.paletteChips) return;
    var old = el.paletteChips.querySelectorAll(".tailored-chip");
    for (var i = 0; i < old.length; i++) {
      if (old[i].parentNode) old[i].parentNode.removeChild(old[i]);
    }
    // The commands are already in this row, so a chip that repeats one
    // is worth nothing: it says the same thing twice.
    var known = {};
    (state.commands || []).forEach(function (command) {
      known[String(command.button || "").toLowerCase()] = true;
    });
    var made = [];
    (chips || []).slice(0, 5).forEach(function (chip) {
      var question = chip.question || "";
      if (!question) return;
      var label = chip.title || question;
      if (known[String(label).toLowerCase()]) return;
      var button = elFrom("button", "palette-chip tailored-chip", escapeHtml(label));
      button.type = "button";
      button.title = chip.sub || question;
      button.setAttribute("data-question", question);
      button.addEventListener("click", function () {
        askForNotifications();
        send(question, false);
      });
      made.push(button);
    });
    made.reverse().forEach(function (button) {
      el.paletteChips.insertBefore(button, el.paletteChips.firstChild);
    });
    // The new questions go to the front of the row, so the row is put
    // back to its beginning: the student is to see the new chips, and
    // not the middle of the row they were reading.
    el.paletteChips.scrollLeft = 0;
    markTheEdges();
  }

  // -- what she can answer ---------------------------------------------
  //
  // The catalogue comes from the service, so the welcome screen, the
  // bubble and the commands are made of the same list and cannot
  // disagree about what PUPA can do.
  function loadCapabilities() {
    return fetch("/api/pupa/capabilities", { headers: { Accept: "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        state.tips = data.tips || [];
        renderCapabilities(data.groups || []);
      })
      .catch(function () { /* the welcome text stays as it is */ });
  }

  function renderCapabilities(groups) {
    if (!el.capabilityGroups) return;
    el.capabilityGroups.innerHTML = "";
    groups.forEach(function (group) {
      var block = elFrom("div", "capability-group");
      var head = elFrom("div", "capability-group-head");
      head.appendChild(elFrom("span", "capability-group-title", escapeHtml(group.title || "")));
      if (group.blurb) {
        head.appendChild(elFrom("span", "capability-group-blurb", escapeHtml(group.blurb)));
      }
      block.appendChild(head);
      var chips = elFrom("div", "capability-chips");
      (group.items || []).forEach(function (item) {
        var chip = elFrom("button", "capability-chip", escapeHtml(item.title || ""));
        chip.type = "button";
        chip.title = item.question || "";
        if (item.needs_connection) {
          chip.title = (item.question || "") + " -- this one needs a connected account.";
        }
        chip.addEventListener("click", function () {
          askCapability(item);
        });
        chips.appendChild(chip);
      });
      block.appendChild(chips);
      el.capabilityGroups.appendChild(block);
    });
  }

  // A capability is either a command -- run from the student's own
  // record -- or a question, which is asked the ordinary way.
  function askCapability(item) {
    if (!item) return;
    // Nothing can be asked without an account, so a capability that
    // needs one opens the sign-in rather than pretending to answer.
    if (!state.user) {
      openAccountPanel();
      pupa.say("Sign in first, and I will answer that one.", 3200);
      return;
    }
    if (item.command) {
      runCommand(item.command, item.question || "");
      return;
    }
    el.input.value = item.question || "";
    autoSize();
    send(item.question || "", false);
  }

  // -- what she says when there is nothing else to say --------------------
  //
  // A student who has just arrived does not know what to ask, so she
  // says one of the things she can do -- but only while there is
  // nothing else on the screen and only while she is idle.  Once the
  // conversation has started she keeps quiet about it.
  var remindTimer = null;

  function remindWhatSheCanDo() {
    if (!state.tips.length || !state.user) return;
    if (state.busy) return;
    if (pupa.state !== "idle" || pupa.walking || pupa.pointing) return;
    // The welcome screen is taken off the page when the conversation
    // starts, and she does not talk over a conversation.
    if (!el.welcome || !el.welcome.parentNode) return;
    state.tipIndex = (state.tipIndex + 1) % state.tips.length;
    pupa.say(state.tips[state.tipIndex], 4600);
  }

  function startReminders() {
    if (remindTimer) clearInterval(remindTimer);
    remindTimer = setInterval(remindWhatSheCanDo, 19000);
  }

  function loadCommands() {
    return fetch("/api/commands").then(function (r) { return r.json(); })
      .then(function (data) {
        state.commands = data.commands || [];
        renderPalette();
      })
      .catch(function () { state.commands = []; });
  }

  // "Did you mean ...?"
  //
  // The line is offered the command it is closest to, and the offer is
  // a button that runs it.  The question itself is not held back: the
  // student gets an answer either way, and the suggestion is there for
  // the times the answer was not the thing they were after.
  function offerCommands(question) {
    var text = (question || "").trim();
    if (text.length < 3) return;
    fetch("/api/suggest", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: text })
    })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        var alternatives = data.alternatives || [];
        if (!alternatives.length) return;
        // The server writes the sentence when the model wrote the
        // offer, and it says the student's own line back to them.
        var said = data.suggestion
          ? data.suggestion
          : "I did not get that as one of my commands, but I think you meant " +
            "**" + alternatives[0].title + "**.";
        var body = addPupaMessage(said);
        var row = elFrom("div", "correction-row");
        alternatives.slice(0, 3).forEach(function (item) {
          var button = elFrom("button", "mini-btn", item.title);
          button.type = "button";
          button.addEventListener("click", function () {
            if (item.name) {
              runCommand(item.name, "");
              return;
            }
            // A question the model wrote is not a command, so it goes
            // into the composer: the student sends it, changes it, or
            // ignores it.
            el.input.value = item.phrase || item.title;
            autoSize();
            el.input.focus();
          });
          row.appendChild(button);
        });
        body.appendChild(row);
      })
      .catch(function () { /* no suggestions; the question is answered anyway */ });
  }

  // -- the live suggestion ------------------------------------------------
  //
  // While the student is typing, PUPA reads the line and says what she
  // thinks was meant -- before the button is pressed, and without the
  // student having to press anything at all.
  //
  // It is the same "did you mean" the page already offers after a
  // command has failed, shown early and shown while the words are
  // still moving.  It never takes the line away: the suggestion sits
  // above the composer, and pressing it **puts the phrase in the
  // composer**, so the student can send it, change it, or ignore it.
  var live = {
    timer: null,
    round: 0,
    node: null
  };

  function liveClear() {
    if (live.node && live.node.parentNode) {
      live.node.parentNode.removeChild(live.node);
    }
    live.node = null;
  }

  function liveOffer(alternatives) {
    liveClear();
    if (!alternatives || !alternatives.length) return;
    var wrap = elFrom("div", "live-suggest");
    wrap.appendChild(elFrom("span", "live-label", "Did you mean"));
    alternatives.slice(0, 2).forEach(function (item, index) {
      var button = elFrom("button", "live-chip");
      button.type = "button";
      button.appendChild(elFrom("span", "live-word", item.title));
      if (item.phrase) {
        button.appendChild(elFrom("span", "live-phrase", item.phrase));
      }
      button.addEventListener("click", function () {
        el.input.value = item.phrase || item.title;
        autoSize();
        el.input.focus();
        liveClear();
      });
      wrap.appendChild(button);
      // The first one arrives a moment after the strip, so that the
      // eye follows the strip and then the word.
      if (index === 0) {
        window.setTimeout(function () {
          button.classList.add("is-in");
        }, 60);
      }
    });
    var host = el.composer.parentNode;
    if (host) host.insertBefore(wrap, el.composer);
    live.node = wrap;
  }

  function liveAsk(text) {
    var round = live.round + 1;
    live.round = round;
    fetch("/api/suggest", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: text, live: true })
    })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        // A newer line has been typed since: that one is the one that
        // matters.
        if (round !== live.round) return;
        liveOffer(data.alternatives || []);
      })
      .catch(function () { /* the strip is a nicety, not a service */ });
  }

  function liveWatch() {
    if (live.timer) {
      window.clearTimeout(live.timer);
      live.timer = null;
    }
    var text = (el.input.value || "").trim();
    if (text.length < 4) {
      liveClear();
      return;
    }
    live.timer = window.setTimeout(function () {
      live.timer = null;
      liveAsk(text);
    }, 420);
  }

  function runCommand(name, question) {
    // A note on the thread, so that a run which does not show up can be
    // seen rather than guessed at.  It says nothing to the student.
    var note = function (text) {
      try { el.thread.setAttribute("data-note", text); } catch (e) { /* no thread */ }
    };
    note("run-start " + name + " busy=" + state.busy);
    if (state.busy) return;
    state.busy = true;
    updateComposerAction();

    if (el.welcome && el.welcome.parentNode) el.welcome.parentNode.removeChild(el.welcome);
    note("run-welcome-gone children=" + el.thread.children.length);
    if (question) addUserMessage(question);
    note("run-user-added children=" + el.thread.children.length);

    var bot = addBotMessage();
    note("run-bot-added children=" + el.thread.children.length);
    bot.tag.textContent = "doing it";
    bot.body.innerHTML =
      '<div class="stage"><span class="stage-dot"></span>' +
      '<span class="stage-text">Working on it\u2026</span></div>';

    pupa.setState("walking");
    pupa.say("On it.", 2600);
    var handedOff = false;

    fetch("/api/commands/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        command: name,
        text: question || "",
        question: question || "",
        session_id: state.sessionId
      })
    }).then(function (response) {
      if (!response.ok) throw new Error("the server answered " + response.status);
      return response.json();
    }).then(function (data) {
      if (!data.matched) {
        // The server does not think this is a command after all, so the
        // question is asked the ordinary way.
        state.busy = false;
        updateComposerAction();
        if (bot.wrap.parentNode) bot.wrap.parentNode.removeChild(bot.wrap);
        handedOff = true;
        send(question, false);
        return;
      }
      bot.body.innerHTML = renderAnswer(data.text || "");
      bot.tag.textContent = data.signed_out ? "sign in to ask" : (data.source || "done");
      if (data.source) {
        renderSources(bot.body, [{
          label: data.source,
          document: data.title || "",
          snippet: "",
          authority: "personal"
        }], false);
      }
      pupa.setState("happy");
      pupa.say(data.signed_out ? "Sign in and I'll do it for you." : "Done. Anything else?", 3400);
      touchConversation(question || data.title || name);
      // The command is part of the conversation, so the chips follow
      // it as well.
      loadSuggestions(state.sessionId);
      note("run-done children=" + el.thread.children.length);
    }).catch(function (error) {
      note("run-error children=" + el.thread.children.length);
      bot.body.innerHTML =
        '<div class="notice notice-warn"><span class="notice-label">That did not work</span>' +
        escapeHtml("I could not run that: " + (error && error.message ? error.message : error)) +
        "</div>";
      bot.tag.textContent = "not done";
      pupa.setState("idle");
    }).then(function () {
      if (handedOff) return;
      state.busy = false;
      updateComposerAction();
      restoreMode();
      runNextQueuedQuestion();
    });
  }

  // ── markdown ─────────────────────────────────────────────
  // The input is escaped first and the HTML is produced afterwards, so
  // a model that emits a <script> tag produces text, not code.

  function inline(text) {
    return text
      .replace(/\*\*\*([^*]+)\*\*\*/g, "<strong><em>$1</em></strong>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[\s(])\*([^*\n]+)\*/g, "$1<em>$2</em>")
      .replace(/(^|[\s(])_([^_\n]+)_/g, "$1<em>$2</em>")
      .replace(/~~([^~]+)~~/g, "<del>$1</del>");
  }

  function renderMarkdown(text) {
    var src = escapeHtml(text || "");
    var stash = [];
    function keep(html) {
      stash.push(html);
      return "\u0001" + (stash.length - 1) + "\u0001";
    }

    src = src.replace(/```[a-zA-Z0-9_+-]*\n?([\s\S]*?)```/g, function (m, code) {
      return keep("<pre><code>" + code.replace(/^\n/, "").replace(/\n$/, "") + "</code></pre>");
    });
    src = src.replace(/`([^`\n]+)`/g, function (m, code) {
      return keep("<code>" + code + "</code>");
    });
    // An absolute address opens in a new tab; a relative one ("/handbook")
    // is the same page, so it stays in this tab. Requiring "https?://" left
    // "[Handbook](/handbook)" on the screen as raw text.
    src = src.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+|\/[^\s)]+)\)/g, function (m, label, href) {
      var sameTab = href.charAt(0) === "/";
      var attrs = sameTab ? "" : ' target="_blank" rel="noopener noreferrer"';
      return keep('<a href="' + href + '"' + attrs + ">" + label + "</a>");
    });

    var lines = src.split("\n");
    var out = [];
    var list = null;
    var para = [];

    function flushPara() {
      // **One line per line the model wrote.**  A paragraph's lines are
      // joined with a break, not a space, so a list the model wrote --
      // one result per line, one class per line -- stays one item per
      // line instead of being crammed into a single sentence.  A
      // transcript that arrived as a wall of "Course: ...; Grade: ..."
      // was unreadable; one course per line is a transcript.
      if (para.length) { out.push("<p>" + para.join("<br>") + "</p>"); para = []; }
    }
    function closeList() {
      if (list) { out.push("</" + list + ">"); list = null; }
    }
    function appendToItem(html) {      for (var i = out.length - 1; i >= 0; i--) {
        if (out[i].slice(-5) === "</li>") {
          out[i] = out[i].slice(0, -5) + " " + html + "</li>";
          return;
        }
      }
      para.push(html);
    }

    // A markdown table is a header row, a separator row of dashes and
    // colons, and then the body rows.  The separator row is what makes
    // it a table: without it, a line that merely happens to contain a
    // pipe is an ordinary sentence, and turning those into tables would
    // mangle the answer.
    function isSeparator(row) {
      if (!/\|/.test(row)) return false;
      var cells = splitRow(row);
      if (!cells.length) return false;
      for (var i = 0; i < cells.length; i++) {
        if (!/^\s*:?-{1,}:?\s*$/.test(cells[i])) return false;
      }
      return true;
    }

    function splitRow(row) {
      var trimmed = row.trim();
      if (trimmed.charAt(0) === "|") trimmed = trimmed.slice(1);
      if (trimmed.charAt(trimmed.length - 1) === "|") trimmed = trimmed.slice(0, -1);
      return trimmed.split("|").map(function (cell) { return cell.trim(); });
    }

    function alignments(separator) {
      return splitRow(separator).map(function (cell) {
        var left = cell.charAt(0) === ":";
        var right = cell.charAt(cell.length - 1) === ":";
        if (left && right) return "center";
        if (right) return "right";
        return "left";
      });
    }

    function cellStyle(align) {
      if (align === "right") return ' style="text-align:right"';
      if (align === "center") return ' style="text-align:center"';
      return "";
    }

    function renderTable(header, align, body) {
      var html = '<div class="md-table-wrap"><table class="md-table"><thead><tr>';
      header.forEach(function (cell, index) {
        html += "<th" + cellStyle(align[index] || "left") + ">" + inline(cell) + "</th>";
      });
      html += "</tr></thead><tbody>";
      body.forEach(function (row) {
        html += "<tr>";
        row.forEach(function (cell, index) {
          html += "<td" + cellStyle(align[index] || "left") + ">" + inline(cell) + "</td>";
        });
        html += "</tr>";
      });
      html += "</tbody></table></div>";
      return html;
    }

    for (var i = 0; i < lines.length; i++) {
      var t = lines[i].trim();

      if (!t) { flushPara(); closeList(); continue; }

      // A table is recognised only when the row after this one is its
      // separator; otherwise the line is ordinary text.
      if (i + 1 < lines.length && /\|/.test(t) && isSeparator(lines[i + 1].trim())) {
        var align = alignments(lines[i + 1].trim());
        var header = splitRow(t);
        var body = [];
        var j = i + 2;
        while (j < lines.length && /\|/.test(lines[j]) && lines[j].trim()) {
          body.push(splitRow(lines[j].trim()));
          j++;
        }
        flushPara(); closeList();
        out.push(renderTable(header, align, body));
        i = j - 1;
        continue;
      }

      var m = /^(#{1,6})\s+(.*)$/.exec(t);
      if (m) {
        flushPara(); closeList();
        var h = Math.min(Math.max(m[1].length, 1), 4);
        out.push("<h" + h + ">" + inline(m[2]) + "</h" + h + ">");
        continue;
      }

      if (/^(\*\s*){3,}$|^(-\s*){3,}$|^(_\s*){3,}$/.test(t)) {
        flushPara(); closeList();
        out.push("<hr>");
        continue;
      }

      if (t.indexOf("&gt;") === 0) {
        flushPara(); closeList();
        out.push("<blockquote>" + inline(t.replace(/^&gt;\s?/, "")) + "</blockquote>");
        continue;
      }

      m = /^[-*+]\s+(.*)$/.exec(t);
      if (m) {
        flushPara();
        if (list !== "ul") { closeList(); out.push("<ul>"); list = "ul"; }
        out.push("<li>" + inline(m[1]) + "</li>");
        continue;
      }

      m = /^\d+[.)]\s+(.*)$/.exec(t);
      if (m) {
        flushPara();
        if (list !== "ol") { closeList(); out.push("<ol>"); list = "ol"; }
        out.push("<li>" + inline(m[1]) + "</li>");
        continue;
      }

      if (list) {
        appendToItem(inline(t));
      } else {
        para.push(inline(t));
      }
    }
    flushPara();
    closeList();

    var html = out.join("\n");
    return html.replace(/\u0001(\d+)\u0001/g, function (m, idx) {
      return stash[+idx] === undefined ? "" : stash[+idx];
    });
  }

  // Citation markers become buttons that open the passage they point at.
  // "S" is a passage from the university corpus; "P" is a piece of the
  // signed-in student's own record, and it is marked differently so that
  // a student can tell at a glance which is which.
  function decorateCitations(html) {
    return html.replace(/\[(S\d+|P\d+)\]/g, function (m, label) {
      var weak = state.weak[label] ? " weak" : "";
      var supplied = state.supplied[label] ? " supplied" : "";
      var personal = state.personal[label] ? " personal" : "";
      var title = state.personal[label]
        ? "Show the passage behind " + label + " (from your own record)"
        : state.supplied[label]
          ? "Show the passage behind " + label + " (supplied, not official)"
          : "Show the passage behind " + label;
      return '<button class="cite' + weak + supplied + personal + '" data-src="' + label +
        '" title="' + title + '">' + label.slice(1) + "</button>";
    });
  }

  function renderAnswer(text) {
    return decorateCitations(renderMarkdown(text));
  }

  // ── source drawer ────────────────────────────────────────
  function sourceByLabel(label) {
    for (var i = 0; i < state.sources.length; i++) {
      if (state.sources[i].label === label) return state.sources[i];
    }
    return null;
  }

  function openSource(label) {
    var src = sourceByLabel(label);
    if (!src) return;
    el.drawerKicker.textContent = "Source " + label;
    el.drawerTitle.textContent = src.document || "Untitled";

    var html = '<h4>The passage</h4><div class="quote">' + escapeHtml(src.snippet || "") + "</div>";

    var meta = [];
    if (src.section) meta.push("Section: " + escapeHtml(src.section));
    if (src.locator) meta.push("Locator: " + escapeHtml(src.locator));
    if (src.authority) meta.push("Authority: " + escapeHtml(src.authority));
    if (src.page) meta.push("Page " + escapeHtml(String(src.page)));
    if (src.url) {
      meta.push('<a href="' + escapeHtml(src.url) + '" target="_blank" rel="noopener noreferrer">' +
        escapeHtml(src.url) + "</a>");
    }
    if (meta.length) html += '<div class="drawer-meta">' + meta.join("<br>") + "</div>";

    // A page saved under several addresses is one page, and the extra
    // addresses are often the more precise one (".../tuition-fee").
    if (src.alt_urls && src.alt_urls.length) {
      var alts = src.alt_urls.map(function (u) {
        return '<a href="' + escapeHtml(u) + '" target="_blank" rel="noopener noreferrer">' +
          escapeHtml(u) + "</a>";
      });
      html += '<h4>Also at</h4><div class="drawer-meta">' + alts.join("<br>") + "</div>";
    }

    el.drawerBody.innerHTML = html;
    el.drawer.classList.add("open");
    el.scrim.classList.add("on");
    // The drawer is open and reachable, so it must stop saying it is
    // hidden, and the focus has to move into it -- a keyboard user who
    // opens a citation with the keyboard has to land inside it.
    el.drawer.setAttribute("aria-hidden", "false");
    if (el.drawerClose) { try { el.drawerClose.focus(); } catch (e) { /* no focus */ } }
  }

  function closeDrawer() {
    stopThePanelRefresh();
    el.drawer.classList.remove("open");
    el.scrim.classList.remove("on");
    el.drawer.setAttribute("aria-hidden", "true");
  }

  // ── messages ─────────────────────────────────────

  // A time and a date on every message, because "what did I ask about
  // the exam on Tuesday" needs the asking to be dated.  The stamp is
  // written once, when the message is made, so a scroll back through an
  // hour of conversation reads like a record and not like a list.
  //
  // The short time is on the face of it and the full moment is in the
  // tooltip: a thread of one hour does not want the date sixty times,
  // and a thread of three days does not want to lose it.
  function timeOfDay(when) {
    var d = when ? new Date(when) : new Date();
    try {
      return d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    } catch (e) {
      return d.getHours() + ":" + (d.getMinutes() < 10 ? "0" : "") + d.getMinutes();
    }
  }

  // The same moment written out in full, for the tooltip.
  function fullMoment(when) {
    var d = when ? new Date(when) : new Date();
    var days = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday",
                "Friday", "Saturday"];
    var months = ["January", "February", "March", "April", "May", "June",
                  "July", "August", "September", "October", "November",
                  "December"];
    return days[d.getDay()] + ", " + d.getDate() + " " + months[d.getMonth()] +
      " " + d.getFullYear() + ", " + timeOfDay(d);
  }

  // A stamp carries its own moment to the browser as a machine-readable
  // datetime, so the time a student sees is also the time a script can
  // read.  The element is the caller's: the caller decides where it sits.
  function stamp(node, when, notRecorded) {
    if (notRecorded) {
      node.textContent = "time not saved";
      node.title = "This conversation was saved before message timestamps were recorded.";
      return node;
    }
    var d = when ? new Date(when) : new Date();
    // The clock is written into the node as well as into its title:
    // a stamp whose text is empty is a gap in the thread, and the
    // student reads the words before they read the tooltip.
    node.textContent = timeOfDay(d);
    node.title = fullMoment(d);
    node.setAttribute("datetime", d.toISOString());
    return node;
  }
  // ── messages ─────────────────────────────────────
  function addUserMessage(text, when, restored) {
    var wrap = elFrom("div", "msg msg-user");
    var head = elFrom("div", "user-head");
    head.appendChild(elFrom("div", "user-name", "You"));
    head.appendChild(stamp(elFrom("div", "msg-time"), when || Date.now(), !!restored && !when));
    wrap.appendChild(head);
    wrap.appendChild(elFrom("div", "bubble", escapeHtml(text)));
    el.thread.appendChild(wrap);
    scrollToEnd();
  }

  function addBotMessage(when, restored) {
    var wrap = elFrom("div", "msg msg-bot");
    var head = elFrom("div", "bot-head");
    head.appendChild(elFrom("div", "bot-mark", "C"));
    head.appendChild(elFrom("div", "bot-name", "CAMPUS.PU"));
    var tag = elFrom("div", "bot-tag", "reading the corpus");
    head.appendChild(tag);
    head.appendChild(stamp(elFrom("div", "msg-time"), when || Date.now(), !!restored && !when));
    wrap.appendChild(head);

    var body = elFrom("div", "answer");
    wrap.appendChild(body);

    var actions = elFrom("div", "bot-actions");
    var copy = elFrom("button", "mini-btn", "Copy");
    var again = elFrom("button", "mini-btn", "Ask again");
    var wrong = elFrom("button", "mini-btn", "That's wrong");
    wrong.title = "Teach it the right answer";
    actions.appendChild(copy);
    actions.appendChild(again);
    actions.appendChild(wrong);
    wrap.appendChild(actions);

    el.thread.appendChild(wrap);
    scrollToEnd();

    return {
      wrap: wrap,
      body: body,
      tag: tag,
      copy: copy,
      again: again,
      wrong: wrong,
      text: ""
    };
  }

  // ── teaching it a correction ─────────────────────────────────
  // The self-learning loop.  When the student says an answer is
  // wrong, the correction becomes a document the assistant can read
  // and cite next time -- with its own provenance, and never labelled
  // as an official university document.
  function openCorrectionForm(bot, question, wrongAnswer) {
    var existing = bot.wrap.querySelector(".correction");
    if (existing) { existing.parentNode.removeChild(existing); return; }

    var form = elFrom("div", "correction");
    form.appendChild(elFrom("div", "correction-title",
      "Teach it the right answer"));

    var answerLabel = elFrom("label", null, "What should it say?");
    var answer = document.createElement("textarea");
    answer.rows = 4;
    answer.placeholder = "The correct answer, in your own words.";

    var sourceLabel = elFrom("label", null, "Where did you get it? (optional)");
    var source = document.createElement("input");
    source.type = "text";
    source.placeholder = "A notice, a handbook, a lecturer's slide...";

    var note = elFrom("div", "correction-note",
      "This is saved as a correction you supplied. It will be marked as " +
      "yours, not as an official university document.");

    var row = elFrom("div", "correction-row");
    var save = elFrom("button", "mini-btn primary", "Save correction");
    var cancel = elFrom("button", "mini-btn", "Cancel");
    row.appendChild(save);
    row.appendChild(cancel);

    form.appendChild(answerLabel);
    form.appendChild(answer);
    form.appendChild(sourceLabel);
    form.appendChild(source);
    form.appendChild(note);
    form.appendChild(row);

    bot.wrap.appendChild(form);
    answer.focus();

    cancel.addEventListener("click", function () {
      form.parentNode.removeChild(form);
    });

    save.addEventListener("click", function () {
      var text = answer.value.trim();
      if (!text) {
        note.textContent = "It needs the right answer before it can save.";
        note.className = "correction-note error";
        return;
      }
      save.disabled = true;
      save.textContent = "Saving...";

      fetch("/corrections", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: question,
          answer: text,
          source: source.value.trim(),
          wrong_answer: wrongAnswer || ""
        })
      }).then(function (r) {
        if (!r.ok) { throw new Error("the server refused it"); }
        return r.json();
      }).then(function (data) {
        note.textContent = "Saved. The index is being rebuilt now, so the " +
          "next question can reach it.";
        note.className = "correction-note saved";
        answer.disabled = true;
        source.disabled = true;
        save.textContent = "Saved";
        if (data && data.item) {
          var row = document.createElement("div");
          row.className = "correction-meta";
          row.textContent = "Authority: " + data.item.authority +
            (data.item.source ? " · " + data.item.source : "");
          note.parentNode.appendChild(row);
        }
        loadKnowledge(false);
        watchReindex(note);
      }).catch(function (error) {
        note.textContent = "It could not be saved: " +
          (error && error.message ? error.message : error);
        note.className = "correction-note error";
        save.disabled = false;
        save.textContent = "Save correction";
      });
    });
  }

  // What the re-index is doing, in the words the student reads.
  //
  // "Saved" is not the end of it: the index is rebuilt in the
  // background, it takes about half a minute, and a rebuild that fails
  // looks exactly like one that worked -- the error goes into the
  // state and nothing else happens.  So the state is asked for, and it
  // is said: "indexing", then "ready" -- or the error, which is the one
  // thing that must not be swallowed.
  function reindexWord(reindex) {
    if (!reindex) return "Saved.";
    if (reindex.running) {
      return "Indexing... the index is being rebuilt. This takes about " +
        "half a minute.";
    }
    if (reindex.error) {
      return "The index could not be rebuilt: " + reindex.error;
    }
    return "Ready -- the next question can reach it.";
  }

  function watchReindex(intro) {
    var tries = 0;
    function poll() {
      fetch("/knowledge").then(function (r) { return r.json(); })
        .then(function (data) {
          var reindex = data.reindex || {};
          intro.textContent = reindexWord(reindex);
          if (reindex.running) {
            intro.className = "correction-note";
            if (tries < 180) {
              tries += 1;
              setTimeout(poll, 1000);
            }
            return;
          }
          intro.className = reindex.error
            ? "correction-note error"
            : "correction-note saved";
          loadKnowledge(false);
        })
        .catch(function () {
          if (tries < 180) {
            tries += 1;
            setTimeout(poll, 2000);
          }
        });
    }
    poll();
  }

  // ── what it has been taught ──────────────────────────────────
  function loadKnowledge(replace) {
    // ``replace`` is false when a panel has just saved something: the
    // confirmation the student is looking at must not be replaced by the
    // list a fraction of a second later.  The list is still there when
    // they open it.
    fetch("/knowledge").then(function (r) { return r.json(); }).then(function (data) {
      var items = data.items || [];
      var body = elFrom("div", "knowledge");

      body.appendChild(elFrom("div", "knowledge-note",
        "This does not train the model. These are documents the assistant " +
        "can read and cite, with their provenance recorded."));

      if (!items.length) {
        body.appendChild(elFrom("div", "knowledge-empty",
          "Nothing yet. When an answer is wrong, press \"That's wrong\" " +
          "under it and the correction is saved here."));
      } else {
        var list = elFrom("div", "knowledge-list");
        items.forEach(function (item) {
          var card = elFrom("div", "knowledge-item");
          card.appendChild(elFrom("div", "knowledge-kind", item.kind));
          card.appendChild(elFrom("div", "knowledge-title", item.title));
          card.appendChild(elFrom("div", "knowledge-authority",
            "Authority: " + item.authority +
            (item.official ? "" : " — not an official document")));
          if (item.source) {
            card.appendChild(elFrom("div", "knowledge-source", item.source));
          }
          if (item.supplied_by) {
            card.appendChild(elFrom("div", "knowledge-by",
              "by " + item.supplied_by +
              (item.supplied_at ? " on " + item.supplied_at.slice(0, 10) : "")));
          }
          list.appendChild(card);
        });
        body.appendChild(list);
      }

      if (replace === false) return;
      el.drawerKicker.textContent = "What you taught it";
      el.drawerTitle.textContent = data.count + " item(s)";
      el.drawerBody.innerHTML = "";
      el.drawerBody.appendChild(body);
    }).catch(function () {
      if (replace === false) return;
      el.drawerBody.innerHTML = '<div class="drawer-meta">The list could not be loaded.</div>';
    });
  }

  // ── teaching it something ─────────────────────────────────
  // Two ways to teach it, side by side: paste the material, or hand
  // it a file.  Both end in the same place -- a document in the corpus
  // that the assistant can read and cite.
  function openTeachPanel() {
    var body = elFrom("div", "correction");

    body.appendChild(elFrom("div", "correction-title", "Teach it something"));

    var intro = elFrom("div", "correction-note",
      "This does not train the model. It adds a document the assistant " +
      "can read and cite, labelled as yours -- never as an official " +
      "university document. The index is rebuilt afterwards, which takes " +
      "a few seconds, so the next question can reach it.");
    // The note is named, so that what it says can be pointed at: a test
    // reads it, and a photograph of the panel shows it.
    intro.id = "teachPanelNote";
    body.appendChild(intro);

    // ── a file ──────────────────────────────────────────────
    var fileLabel = elFrom("label", null, "A file");
    body.appendChild(fileLabel);

    var drop = elFrom("div", "teach-drop");
    drop.id = "teachPanelDrop";
    var dropText = elFrom("div", "teach-drop-text");
    dropText.innerHTML =
      "<strong>Drop a file here</strong><br>" +
      "or choose one &mdash; PDF, Excel, Word, CSV, TXT, Markdown, PNG, JPG";
    drop.appendChild(dropText);

    var fileInput = document.createElement("input");
    fileInput.type = "file";
    fileInput.id = "teachPanelFile";
    fileInput.style.display = "none";
    drop.appendChild(fileInput);

    var choose = elFrom("button", "mini-btn", "Choose a file");
    choose.type = "button";
    choose.id = "teachPanelChoose";
    drop.appendChild(choose);
    body.appendChild(drop);

    var picked = elFrom("div", "correction-note");
    picked.id = "teachPanelPicked";
    body.appendChild(picked);

    // ── or text ─────────────────────────────────────────────
    var titleLabel = elFrom("label", null, "What is it? (optional)");
    var title = document.createElement("input");
    title.type = "text";
    title.id = "teachPanelTitle";
    title.placeholder = "CSE 322 course outline, the exam notice...";
    body.appendChild(titleLabel);
    body.appendChild(title);

    var textLabel = elFrom("label", null, "Or paste the material");
    var text = document.createElement("textarea");
    text.id = "teachPanelText";
    text.placeholder = "Paste the notice, the note, the table, the rule...";
    body.appendChild(textLabel);
    body.appendChild(text);

    var sourceLabel = elFrom("label", null, "Where did it come from? (optional)");
    var source = document.createElement("input");
    source.type = "text";
    source.id = "teachPanelSource";
    source.placeholder = "A notice, a handbook, a lecturer's slide...";
    body.appendChild(sourceLabel);
    body.appendChild(source);

    var row = elFrom("div", "correction-row");
    var upload = elFrom("button", "mini-btn primary", "Upload the file");
    upload.id = "teachPanelUpload";
    var save = elFrom("button", "mini-btn", "Save the text");
    save.id = "teachPanelSave";
    var close = elFrom("button", "mini-btn", "Close");
    row.appendChild(upload);
    row.appendChild(save);
    row.appendChild(close);
    body.appendChild(row);

    var other = elFrom("div", "correction-note");
    other.innerHTML =
      "<strong>Two other ways to teach it.</strong><br>" +
      "&bull; An answer is wrong &mdash; press <em>That's wrong</em> under " +
      "it, and the correction is saved with the question it answers.<br>" +
      "&bull; From the command line:<br>" +
      '<code>campus-pu add &lt;file&gt; --source "..."</code><br>' +
      '<code>campus-pu correct "&lt;question&gt;" --answer "..." --source "..."</code>';
    body.appendChild(other);

    close.addEventListener("click", closeDrawer);

    // ── the chosen file ─────────────────────────────────────
    var chosen = null;

    function showPicked() {
      if (!chosen) {
        picked.textContent = "";
        picked.className = "correction-note";
        return;
      }
      var size = Math.max(1, Math.round(chosen.size / 1024));
      picked.textContent = chosen.name + " (" + size + " KB) is ready to upload.";
      picked.className = "correction-note saved";
    }

    function takeFile(file) {
      if (!file) return;
      chosen = file;
      showPicked();
    }

    choose.addEventListener("click", function () {
      fileInput.click();
    });

    fileInput.addEventListener("change", function () {
      takeFile(fileInput.files && fileInput.files[0]);
    });

    ["dragenter", "dragover"].forEach(function (name) {
      drop.addEventListener(name, function (event) {
        event.preventDefault();
        event.stopPropagation();
        drop.classList.add("over");
      });
    });

    ["dragleave", "drop"].forEach(function (name) {
      drop.addEventListener(name, function (event) {
        event.preventDefault();
        event.stopPropagation();
        drop.classList.remove("over");
      });
    });

    drop.addEventListener("drop", function (event) {
      var files = event.dataTransfer && event.dataTransfer.files;
      if (files && files.length) takeFile(files[0]);
    });

    // ── uploading ───────────────────────────────────────────
    upload.addEventListener("click", function () {
      if (!chosen) {
        intro.textContent = "Choose a file first -- drop one on the box above, " +
          "or use the button.";
        intro.className = "correction-note error";
        return;
      }
      var data = new FormData();
      data.append("file", chosen);
      data.append("title", title.value.trim());
      data.append("source", source.value.trim());

      upload.disabled = true;
      upload.textContent = "Uploading...";
      intro.textContent = chosen.type.indexOf("image") === 0
        ? "Reading the picture -- that needs a model that can see, and it " +
          "takes a moment."
        : "Saving the file, and rebuilding the index...";
      intro.className = "correction-note";

      fetch("/knowledge/upload", { method: "POST", body: data })
        .then(function (r) {
          return r.json().then(function (body) {
            if (!r.ok) throw new Error(body.detail || "it could not be saved");
            return body;
          });
        })
        .then(function (body) {
          intro.textContent = body.message ||
            "Saved. The index is being rebuilt now, so the next question can reach it.";
          intro.className = "correction-note saved";
          upload.disabled = false;
          upload.textContent = "Uploaded";
          chosen = null;
          fileInput.value = "";
          showPicked();
          title.value = "";
          source.value = "";
          loadKnowledge(false);
          // The re-index is watched, and said: the student is told when
          // it is ready, and told when it failed.
          watchReindex(intro);
        })
        .catch(function (error) {
          intro.textContent = "It could not be uploaded: " +
            (error && error.message ? error.message : error);
          intro.className = "correction-note error";
          upload.disabled = false;
          upload.textContent = "Upload failed";
        });
    });

    save.addEventListener("click", function () {
      var payload = {
        text: text.value.trim(),
        title: title.value.trim(),
        source: source.value.trim()
      };
      if (!payload.text) {
        intro.textContent = "It needs the material itself before it can save.";
        intro.className = "correction-note error";
        return;
      }
      save.disabled = true;
      save.textContent = "Saving...";
      fetch("/knowledge", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      }).then(function (r) {
        return r.json().then(function (data) {
          if (!r.ok) throw new Error(data.detail || "it could not be saved");
          return data;
        });
      }).then(function (data) {
        intro.textContent = data.message ||
          "Saved. The index is being rebuilt now, so the next question can reach it.";
        intro.className = "correction-note saved";
        save.disabled = false;
        save.textContent = "Saved";
        text.value = "";
        title.value = "";
        source.value = "";
        loadKnowledge(false);
      }).catch(function (error) {
        intro.textContent = "It could not be saved: " +
          (error && error.message ? error.message : error);
        intro.className = "correction-note error";
        save.disabled = false;
        save.textContent = "Save the text";
      });
    });

    el.drawerKicker.textContent = "Teach it";
    el.drawerTitle.textContent = "Give it something it does not know";
    el.drawerBody.innerHTML = "";
    el.drawerBody.appendChild(body);
    el.drawer.classList.add("open");
    el.scrim.classList.add("on");
    text.focus();
  }

  function renderSources(container, sources, open) {
    if (!sources || !sources.length) return null;
    var box = elFrom("div", "sources" + (open ? " open" : ""));
    var head = elFrom("button", "sources-head");
    head.type = "button";
    head.innerHTML = '<span class="chev">&#9656;</span> Sources (' + sources.length + ")";
    head.addEventListener("click", function () {
      box.classList.toggle("open");
    });
    box.appendChild(head);

    var list = elFrom("div", "sources-list");
    sources.forEach(function (src) {
      var isPersonal = (src.authority || "").toLowerCase() === "personal";
      var row = elFrom("button", "source-row" + (isPersonal ? " personal" : ""));
      row.type = "button";
      row.innerHTML =
        '<span class="src-label">' + escapeHtml(src.label) + "</span>" +
        '<span class="src-body">' +
        '<span class="src-title">' + escapeHtml(src.document || "") + "</span>" +
        '<span class="src-snip">' + escapeHtml(src.snippet || "") + "</span>" +
        (isPersonal
          ? '<span class="src-meta">from your own record</span>'
          : src.url ? '<span class="src-meta">' + escapeHtml(src.url) + "</span>" : "") +
        "</span>";
      row.addEventListener("click", function () { openSource(src.label); });
      list.appendChild(row);
    });
    box.appendChild(list);
    container.appendChild(box);
    return box;
  }

  // The reason inside a note about the backend, without the words the
  // note puts in front of it.
  function theReasonInTheNote(note) {
    var text = String(note == null ? "" : note).trim();
    var at = text.indexOf(": ");
    return at === -1 ? "" : text.slice(at + 2).trim();
  }

  // Is this note the reason that has already been said?
  //
  // The notice at the top of the answer carries the reason, and a note
  // that carries the same reason under the same heading is the same
  // sentence twice -- and a reply that repeats itself reads as a fault
  // in the reply.  So the note is dropped when the reason in it is the
  // reason that was already said.
  function theReasonIsAlreadySaid(note, error) {
    var reason = theReasonInTheNote(note).toLowerCase();
    var given = String(error == null ? "" : error)
      .replace(/^model backend failure:\s*/i, "")
      .trim()
      .toLowerCase();
    if (!reason || !given) return false;
    return reason.indexOf(given) >= 0 || given.indexOf(reason) >= 0;
  }

  // **What the student can do about a backend that failed.**
  //
  // The reason the backend gives is written for whoever is debugging
  // it.  The student needs to know whether to wait, to change the
  // model, or to come back tomorrow -- so the reason is turned into
  // the one thing that can be done, and the raw reason is kept under
  // it for whoever wants the detail.
  function whatToDoAboutTheFailure(reason) {
    var text = (reason || "").trim();
    if (!text) {
      return "The model could not be reached, so there was no answer to give.";
    }
    text = text.replace(/^model backend failure:\s*/i, "");
    var lower = text.toLowerCase();
    var advice = "";
    if (lower.indexOf("no longer available") !== -1 || lower.indexOf("retired") !== -1) {
      advice = "Google will not let this key use the model any more. " +
        "A different model has to be chosen in Settings, and then the " +
        "question can be asked again.";
    } else if (lower.indexOf("429") !== -1 || lower.indexOf("quota") !== -1 ||
               lower.indexOf("rate limit") !== -1) {
      advice = "The allowance for this key is used up. It will work again " +
        "when the allowance is renewed, so the question can be asked again " +
        "later.";
    } else if (lower.indexOf("404") !== -1) {
      advice = "The model that was asked for does not exist. A different " +
        "model has to be chosen in Settings, and then the question can be " +
        "asked again.";
    } else if (lower.indexOf("api key") !== -1 || lower.indexOf("permission") !== -1 ||
               lower.indexOf("401") !== -1 || lower.indexOf("403") !== -1) {
      advice = "Google did not accept the key, so there was no answer to " +
        "give. A key that works has to be pasted into the AI model panel " +
        "in the top bar.";
    } else {
      advice = "The model could not be reached. The question can be asked " +
        "again in a moment.";
    }
    return escapeHtml(advice) +
      '<br><span class="notice-detail">' + escapeHtml(text) + "</span>";
  }

  function showStatus(text, kind) {
    if (!text) { el.statusPill.hidden = true; return; }
    el.statusPill.hidden = false;
    el.statusPill.textContent = text;
    el.statusPill.className = "pill" + (kind ? " " + kind : "");
  }

  // The pill has two jobs: it shows what the assistant is doing right
  // now, and it shows which backend is doing it.  The second one is
  // permanent, so it is restored when the first one is finished with.
  function restoreMode() {
    if (state.modeLabel) {
      showStatus(state.modeLabel, state.modeKind);
    } else {
      showStatus("");
    }
  }

  // ── streaming ────────────────────────────────────────────
  function parseStream(buffer) {
    // Server-sent events: blocks separated by a blank line.
    var events = [];
    var parts = buffer.split(/\r?\n\r?\n/);
    var tail = parts.pop();
    parts.forEach(function (block) {
      var name = "message";
      var dataLines = [];
      block.split(/\r?\n/).forEach(function (line) {
        if (line.indexOf("event:") === 0) name = line.slice(6).trim();
        else if (line.indexOf("data:") === 0) dataLines.push(line.slice(5).trim());
      });
      if (!dataLines.length) return;
      var raw = dataLines.join("\n");
      var payload = null;
      try { payload = JSON.parse(raw); } catch (e) { payload = { text: raw }; }
      events.push({ name: name, data: payload });
    });
    return { events: events, tail: tail };
  }

  function updateQueueStatus() {
    if (!el.queueStatus) return;
    var queued = [];
    for (var i = 0; i < state.queuedQuestions.length; i++) {
      if (state.queuedQuestions[i].sessionId === state.sessionId) {
        queued.push(state.queuedQuestions[i].question);
      }
    }
    if (!queued.length) {
      el.queueStatus.hidden = true;
      el.queueStatus.textContent = "";
      el.queueStatus.title = "";
      return;
    }
    var next = queued[0];
    el.queueStatus.hidden = false;
    el.queueStatus.textContent = queued.length === 1
      ? "Queued next: " + next
      : queued.length + " questions queued · Next: " + next;
    el.queueStatus.title = next;
  }

  function queueNextQuestion(question) {
    state.queuedQuestions.push({ question: question, sessionId: state.sessionId });
    liveClear();
    el.input.value = "";
    updateQueueStatus();
    autoSize();
    pupa.say("Queued after this answer.", 2600);
  }

  function runNextQueuedQuestion() {
    if (state.busy || !state.queuedQuestions.length) return;
    var index = -1;
    for (var i = 0; i < state.queuedQuestions.length; i++) {
      if (state.queuedQuestions[i].sessionId === state.sessionId) { index = i; break; }
    }
    if (index < 0) return;
    var queued = state.queuedQuestions.splice(index, 1)[0];
    updateQueueStatus();
    send(queued.question, false);
    // PUPA-only actions finish synchronously and do not create a busy turn.
    // Continue draining those items rather than leaving the queue asleep.
    if (!state.busy) runNextQueuedQuestion();
  }

  function send(question, replace) {
    question = (question || "").trim();
    if (!question) return;
    if (state.busy) {
      queueNextQuestion(question);
      return;
    }
    // The strip is about the line that is being sent, so it goes when
    // the line goes.
    liveClear();

    // "@pupa ..." is the student talking to the cat, not asking the
    // university a question.
    if (!replace) {
      if (question.charAt(0) === "@") {
        el.input.value = "";
        autoSize();
        pupaAct(question);
        return;
      }
    }

    // A line that asks for one of the things PUPA can do is not a
    // question at all: it is a command, and it is done from the
    // account's own connections rather than answered by the model.
    if (!replace) {
      var command = matchCommand(question);
      if (command) {
        el.input.value = "";
        autoSize();
        runCommand(command.name, question);
        return;
      }
      // The line did not match a command, but it may still have been
      // meant as one.  The question is answered as well -- the student
      // gets the answer they asked for -- and the command it was
      // probably meant to be is offered beside it.
      offerCommands(question);
    }

    // The composer is cleared here, not by whoever called send(), so
    // that every route clears it -- the Enter key, the send button and
    // the suggested questions alike.  A question that stays in the box
    // after it has been asked looks like it has not been sent.
    el.input.value = "";
    autoSize();

    state.personalNotes = [];
    // The chat this turn belongs to.  The answer can arrive after the
    // student has deleted that chat, and then it must not put the chat
    // back into the list.
    var turnSession = state.sessionId;
    state.busy = true;
    // The composer is no longer a send button while the answer is
    // arriving; it is a Stop button. Keep that one enabled so the
    // student can actually interrupt a long answer.
    el.send.disabled = false;
    showStatus("thinking…");
    // PUPA puts on what she is about to do: an engineer for a
    // calculation, a teacher for an explanation, and her everyday
    // collar for everything else.
    pupa.setCostume(costumeFor(question));
    pupa.work = costumeFor(question);
    // She goes looking for it: the glass comes out of her paw and she
    // sweeps it about until she has found it.
    pupa.setState("searching");
    pupa.say("Let me look into that…", 3000);

    if (el.welcome && el.welcome.parentNode) el.welcome.parentNode.removeChild(el.welcome);
    if (!replace) addUserMessage(question);

    var bot = addBotMessage();
    var body = bot.body;

    // Until the first word of the answer arrives the box is not empty: it
    // says which stage the assistant is in, so a slow model on a slow
    // laptop looks like work in progress and not like a hang.  The first
    // paint() replaces all of this.
    body.innerHTML =
      '<div class="stage"><span class="stage-dot"></span>' +
      '<span class="stage-text">Searching the documents\u2026</span></div>' +
      '<div class="skeleton" aria-hidden="true"><i></i><i></i><i></i></div>';
    bot.tag.textContent = "searching";

    var rendered = "";
    var pending = false;
    var lastPaint = 0;
    // The repaint that is waiting to happen, and the frame it is
    // waiting for.  When the answer is finished they are both
    // thrown away -- see finish() below.
    var paintTimer = null;
    var paintFrame = null;
    function paint() {
      pending = false;
      paintFrame = null;
      lastPaint = Date.now();
      body.innerHTML = renderAnswer(rendered) + '<span class="caret"></span>';
      scrollToEnd();
    }
    // Re-rendering the whole answer on every token is the expensive part
    // of streaming; at most one repaint per 60 ms is indistinguishable
    // to the eye and keeps long answers smooth.
    function schedule() {
      if (pending) return;
      pending = true;
      var wait = Math.max(0, 60 - (Date.now() - lastPaint));
      paintTimer = setTimeout(function () {
        paintTimer = null;
        paintFrame = requestAnimationFrame(paint);
      }, wait);
    }

    var controller = new AbortController();
    state.abort = controller;
    // The answer can be stopped by the student, and the half of it
    // that has arrived is kept rather than thrown away -- a long
    // answer that is cut short is still worth reading.
    setStopping(true);
    // Which chat the answer on its way belongs to.  The student can
    // open another chat while this one is still being written, and the
    // answer must only be stopped for the chat it belongs to.
    state.abortSession = state.sessionId;
    fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question: question,
        session_id: state.sessionId,
        replace: !!replace
      }),
      signal: controller.signal
    }).then(function (response) {
      if (!response.ok || !response.body) {
        throw new Error("the server answered " + response.status);
      }
      var reader = response.body.getReader();
      var decoder = new TextDecoder("utf-8");
      var buffer = "";

      function pump() {
        return reader.read().then(function (result) {
          if (result.done) {
            buffer += decoder.decode();
            var tailEvents = parseStream(buffer).events;
            tailEvents.forEach(function (event) { handle(event); });
            return;
          }
          buffer += decoder.decode(result.value, { stream: true });
          var parsed = parseStream(buffer);
          buffer = parsed.tail;
          parsed.events.forEach(function (event) { handle(event); });
          return pump();
        });
      }

      function handle(event) {
        var data = event.data || {};
        if (event.name === "meta") {
          state.sources = data.sources || [];
          state.supplied = {};
          state.personal = {};
          state.sources.forEach(function (src) {
            var authority = (src.authority || "").toLowerCase();
            if (authority === "personal") {
              // The student's own record.  It is not "supplied" in the
              // sense of a document they typed in; it is their own
              // account, and the marker says so.
              state.personal[src.label] = true;
            } else if (authority && authority !== "official" && authority !== "university") {
              state.supplied[src.label] = true;
            }
          });
          var reading = data.personal
            ? "reading your record"
            : "reading the corpus";
          bot.tag.textContent = data.context_used
            ? reading + " · using the conversation"
            : reading;
          if (data.personal_notes && data.personal_notes.length) {
            state.personalNotes = data.personal_notes;
          }
          var stageText = body.querySelector(".stage-text");
          if (stageText && !rendered) {
            var n = state.sources.length;
            stageText.textContent = n
              ? "Reading " + n + " passage" + (n === 1 ? "" : "s") + "\u2026"
              : "Checking whether the corpus covers this\u2026";
          }
          pupa.setState("reading");
          if (pupa.costume === "everyday") pupa.setCostume("reader");
          // She says where she is looking, and not only how much she
          // has read: the student can see which of their own things
          // she is about to open.
          pupa.say(pupa.whereLooking(), 3200);
        } else if (event.name === "delta") {
          if (!rendered) bot.tag.textContent = "writing the answer";
          pupa.setState("talking");
          rendered += data.text || "";
          schedule();
        } else if (event.name === "done") {
          finish(data.answer || {});
          // The service says what was learnt, so that the learning can
          // be shown instead of guessed at.
          if (data.learned) pupa.learn(data.learned);
          // **The chips follow the chat.**  The answer has changed what
          // the student would usefully ask next, so the row of chips is
          // asked for again -- with the chat it is about.
          loadSuggestions(state.sessionId);
        }
      }

      return pump();
    }).catch(function (error) {
      // **The answer was stopped on purpose.**  The student deleted the
      // chat while it was being written, so there is nothing to say
      // about a service that is not running: the service is running
      // fine, the answer was called off.  The half-written answer goes,
      // and the chat stays gone.
      if (error && error.name === "AbortError") {
        // **The half that arrived is kept.** Stopping an answer is not
        // throwing it away: whatever was written is left on the page
        // and marked as stopped, so a student who cut a long answer
        // short can still read the part that came through.
        if (!rendered.trim()) {
          body.innerHTML =
            '<div class="notice notice-warn">You stopped the answer before ' +
            "any of it arrived.</div>";
        }
        body.insertAdjacentHTML(
          "beforeend",
          '<div class="notice notice-quiet">Stopped by you — the answer ' +
            "above is what arrived before you stopped it.</div>"
        );
        bot.tag.textContent = "stopped";
        pupa.setState("idle");
        setStopping(false);
        return;
      }
      // The service is not answering.  Say what to do about it, because
      // "Failed to fetch" tells the student nothing they can act on.
      // The answer already streamed is kept above the notice rather
      // than replaced by it.
      body.insertAdjacentHTML(
        "afterbegin",
        '<div class="notice notice-warn">' +
        '<span class="notice-label">The service is not running</span>' +
        "CAMPUS.PU could not be reached, so there was no answer to give.<br>" +
        "Start it with <code>run_campus_pu.bat</code> and try again." +
        "</div>"
      );
      var again = elFrom("button", "mini-btn", "Try again");
      again.addEventListener("click", function () {
        body.parentNode.removeChild(body.parentNode);
        send(question, replace);
      });
      body.appendChild(again);
      bot.tag.textContent = "not running";
      pupa.setState("idle");
      pupa.say("The service is not running, so I had nothing to read.", 5000);
    }).then(function () {
      state.busy = false;
      state.abort = null;
      state.abortSession = "";
      setStopping(false);
      restoreMode();
      runNextQueuedQuestion();
    });

    function finish(answer) {
      // A repaint that was waiting to happen is thrown away.  The
      // answer is finished, and a late repaint would put the
      // streamed text back over it -- and would take away the node
      // that PUPA is about to point at, because a node that is no
      // longer in the page measures nothing at all.
      if (paintTimer) {
        clearTimeout(paintTimer);
        paintTimer = null;
      }
      if (paintFrame) {
        cancelAnimationFrame(paintFrame);
        paintFrame = null;
      }
      pending = false;
      state.weak = {};
      var citations = answer.citations || {};
      (citations.citations || []).forEach(function (c) {
        if (typeof c.support === "number" && c.support < 0.35) state.weak[c.label] = true;
      });

      var text = answer.answer || "";

      // **A failure is not an answer.**
      //
      // The backend can fail -- the allowance is spent, the model has
      // been retired, the network is not there -- and then the answer
      // comes back empty with the reason in `error`.  The reason was
      // not read at all, so the student was shown an empty bubble
      // labelled "answered", and an allowance that had run out looked
      // exactly like a question nobody could answer.  So the failure
      // is read here, and it is said.
      var failed = !!(answer.failed || answer.error);

      if (failed) {
        body.innerHTML =
          '<div class="notice notice-warn">' +
          '<span class="notice-label">The model backend failed</span>' +
          whatToDoAboutTheFailure(answer.error) +
          "</div>";
      } else {
        body.innerHTML = renderAnswer(text);
      }

      // The answer, as it should be spoken.  The server sends it with
      // the markdown, the citations and the tables taken out, so the
      // rule for it is written down in one place and the text on the
      // screen is untouched.
      state.lastSpeech = failed ? "" : (answer.speech || text);
      if (voice.speak && state.lastSpeech) speakAnswer(state.lastSpeech);

      if (answer.refused) {
        body.appendChild(elFrom("div", "notice notice-refusal",
          '<span class="notice-label">Refused</span>' +
          escapeHtml(answer.refusal_reason || "The corpus does not cover this.")));
      }
      // The citation report is not shown.  "1/2 citations point at a
      // passage that supports the sentence (100%)" is the inside of the
      // answering layer, not an answer: a student cannot act on it, and
      // under every reply it read like a fault in the reply.  The
      // numbers stay in the payload, for the checks and for the
      // benchmark.

      // **A refusal is shown with no sources.**  The list above came
      // from the meta event, before the model wrote a word, and a
      // refusal that arrives with a source list under it reads as
      // though the sources were the answer -- the same wrongness the
      // server already refuses to send.  The documents that were read
      // stay in the retrieval list for anyone who wants to see them.
      renderSources(body, answer.refused ? [] : state.sources, false);

      // The connection notes.  These are not warnings about the answer;
      // they are why the answer might be thinner than it should be --
      // "SIMS is not connected", "Google Classroom is not connected".
      var notes = answer.personal_notes || state.personalNotes || [];
      // **A note the answer already says is not said again.**
      //
      // The answer carries the record's own note -- "The exam page of
      // your SIMS could not be read (nothing was found there)." -- and
      // the box under it said the same sentence again.  The student
      // read one note twice under one answer, and a reply that repeats
      // itself looks like a fault in the reply.
      //
      // The answer comes first and it is the better sentence, so the
      // box keeps only the notes the answer does not carry.  A box with
      // nothing left in it is not drawn.
      notes = notes.filter(function (note) {
        return !theNoteIsAlreadySaid(note, text);
      });
      if (notes.length) {
        body.appendChild(elFrom("div", "notice notice-info",
          '<span class="notice-label">Your connections</span>' +
          notes.map(escapeHtml).join("<br>")));
      }

      // **A failure of the backend is not a warning about the
      // sources.**  The notes that are about the backend -- the
      // allowance ran out, the model was retired -- are said under
      // their own heading, and the warnings about the answer keep the
      // heading they had.  Under "Check the sources" a spent
      // allowance read like a fault in the corpus, and the student was
      // sent to look at documents that were never the problem.
      var backendNotes = (answer.backend_notes || []).filter(function (note) {
        // The reason the notice above carries is not carried again
        // under the same heading.
        return !failed || !theReasonIsAlreadySaid(note, answer.error);
      });
      if (backendNotes.length) {
        body.appendChild(elFrom("div", "notice notice-warn",
          '<span class="notice-label">The model backend failed</span>' +
          backendNotes.map(escapeHtml).join("<br>")));
      }

      var warnings = answer.warnings || [];
      if (warnings.length) {
        var w = elFrom("div", "notice notice-warn",
          '<span class="notice-label">Check the sources</span>' +
          warnings.map(escapeHtml).join("<br>"));
        body.appendChild(w);
      }

      // A question about the student's own record that could not be
      // answered is not a question the corpus failed to cover, and
      // saying "not in the corpus" sends the student to the wrong
      // office -- they need their own SIMS page, not the Controller's.
      // Signed out, the answer is to sign in.
      bot.tag.textContent = failed
        ? "not answered"
        : (answer.refused
            ? (answer.signed_out
                ? "sign in to ask"
                : (answer.personal_question ? "not in your record" : "not in the corpus"))
            : answer.personal ? "answered from your record" : "answered");

      // PUPA has said what she had to say, and then she cleans her paw,
      // which is how a cat says thank you.
      pupa.setCostume(pupa.work && pupa.work !== "everyday" ? pupa.work : outfitForTheDay());
      pupa.setState("happy");
      pupa.say(failed
        ? "The model could not be reached, so I had nothing to say."
        : (answer.refused
            ? "I could not find that in the documents."
            : (answer.personal ? "That came from your own record." : "Here it is.")), 3600);
      pupa.lickLater = true;
      setTimeout(function () {
        if (pupa.pointing) {
          // She is showing you where the answer is.  She cleans her
          // paw when she has finished pointing.
          return;
        }
        pupa.lickLater = false;
        pupa.lick(2600);
      }, 3800);
      bot.copy.addEventListener("click", function () {
        var done = function () {
          bot.copy.textContent = "Copied";
          setTimeout(function () { bot.copy.textContent = "Copy"; }, 1400);
        };
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(done, function () { bot.copy.textContent = "Failed"; });
        } else {
          done();
        }
      });
      bot.again.addEventListener("click", function () {
        if (state.busy) return;
        var previous = bot.wrap.previousElementSibling;
        if (previous && previous.classList.contains("msg-user")) {
          var bubble = previous.querySelector(".bubble");
          if (bubble) {
            previous.parentNode.removeChild(previous);
            bot.wrap.parentNode.removeChild(bot.wrap);
            // The answer she was showing is gone, so the pointer goes
            // with it.  She will point at the new one when it arrives.
            pupa.unpoint();
            send(bubble.textContent, true);
            return;
          }
        }
      });

      bot.wrong.addEventListener("click", function () {
        var asked = answer.question || "";
        if (!asked) {
          var bubble = bot.wrap.previousElementSibling;
          if (bubble && bubble.classList.contains("msg-user")) {
            var node = bubble.querySelector(".bubble");
            if (node) asked = node.textContent;
          }
        }
        openCorrectionForm(bot, asked, text);
      });

      // **A chat that was deleted while its answer was on its way is
      // not put back.**  The service was asked to forget the chat and
      // will not write it back -- but the browser would have added it
      // again here, under a new id, so a chat the student had just
      // deleted would reappear in the sidebar with the question still
      // on it, and the service had never heard of it.  The turn knows
      // which chat it belongs to, and a chat that has been deleted is
      // not added.
      if (!state.deleted[turnSession]) {
        touchConversation(question);
      }
      // The chips are the student's, and what they have in front of them
      // has just changed: a new row is asked for after every answer.
      loadSuggestions();
      scrollToEnd();

      // PUPA comes to the answer and points at it.  She waits for the
      // thread to settle first, so that she measures where the answer
      // actually ended up rather than where it was a moment ago.
      setTimeout(function () {
        // The node is looked up now, not now-and-a-moment-ago, so
        // that it is the answer that is on the screen and not the
        // one that was there a moment ago.
        var answerNode = body.firstElementChild || body;
        if (answerNode) pupa.pointAt(answerNode);
      }, 180);
    }
  }

  // ── the theme ──────────────────────────────────────────────
  // Three settings, not two: "system" follows the operating system,
  // and it is the default for a student who has never expressed a
  // preference.  The button cycles through all three, because a
  // student who wants to go back to following the system has to be
  // able to get there without clearing the site's storage.
  var THEME_KEY = "campuspu.theme";
  var THEMES = ["system", "light", "dark"];
  var THEME_LABELS = {
    system: "Follow the system theme",
    light: "Switch to the light theme",
    dark: "Switch to the dark theme"
  };
  var SUN = '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>';
  var MOON = '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>';

  function storedTheme() {
    try {
      var value = localStorage.getItem(THEME_KEY);
      return THEMES.indexOf(value) >= 0 ? value : "system";
    } catch (e) {
      return "system";
    }
  }

  function systemIsDark() {
    return !!(window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
  }

  function applyTheme(preference) {
    var dark = preference === "dark" || (preference === "system" && systemIsDark());
    document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
    var button = document.getElementById("themeBtn");
    var icon = document.getElementById("themeIcon");
    if (button) {
      button.title = THEME_LABELS[preference];
      button.setAttribute("aria-label", THEME_LABELS[preference]);
    }
    if (icon) {
      // The icon shows the mode the *next* click moves to, so a sun
      // means "it is dark now, click for light".
      icon.innerHTML = dark ? SUN : MOON;
    }
  }

  function initTheme() {
    var button = document.getElementById("themeBtn");
    applyTheme(storedTheme());
    if (!button) return;
    button.addEventListener("click", function () {
      var next = THEMES[(THEMES.indexOf(storedTheme()) + 1) % THEMES.length];
      try {
        localStorage.setItem(THEME_KEY, next);
      } catch (e) { /* private mode; the theme still changes for this page */ }
      applyTheme(next);
    });
    // The operating system changing its mind only matters while the
    // student has asked for the system to be followed.
    if (window.matchMedia) {
      var media = window.matchMedia("(prefers-color-scheme: dark)");
      var listener = function () {
        if (storedTheme() === "system") applyTheme("system");
      };
      if (media.addEventListener) media.addEventListener("change", listener);
      else if (media.addListener) media.addListener(listener);
    }
  }

  // ── conversations in the sidebar ─────────────────────────
  function loadConversations() {
    // A signed-in student's chats belong to their account, so the list
    // comes from the server: it is the same on another machine and the
    // same after the service has been restarted.  Signed out there is
    // nobody to own a list, and the browser keeps its own.
    if (state.user) {
      refreshConversations();
      return;
    }
    try {
      state.conversations = JSON.parse(localStorage.getItem("campuspu.conversations") || "[]");
    } catch (e) {
      state.conversations = [];
    }
  }

  function refreshConversations() {
    return api("/chat/conversations").then(function (data) {
      state.conversations = (data.conversations || []).map(function (item) {
        return { id: item.id, title: item.title || "(no question yet)", at: item.at, turns: item.turns || 0 };
      });
      renderHistory();
      return state.conversations;
    }).catch(function () {
      // The server may have restarted or be unreachable.  The list in
      // the browser is still better than an empty sidebar, so it is
      // kept and nothing is thrown at the student.
      return state.conversations;
    });
  }

  function saveConversations() {
    if (state.user) return;  // the account is the list; the browser's copy is not
    try {
      localStorage.setItem("campuspu.conversations", JSON.stringify(state.conversations.slice(0, 40)));
    } catch (e) { /* private mode; the list is a convenience, not state */ }
  }

  function touchConversation(question) {
    var title = question.length > 46 ? question.slice(0, 46) + "…" : question;
    var existing = null;
    for (var i = 0; i < state.conversations.length; i++) {
      if (state.conversations[i].id === state.sessionId) { existing = state.conversations[i]; break; }
    }
    if (existing) {
      existing.title = title;
      existing.at = Date.now();
    } else {
      state.conversations.unshift({ id: state.sessionId, title: title, at: Date.now() });
    }
    saveConversations();
    if (state.user) {
      // The server wrote the turn, so the server has the authoritative
      // list; it is read back rather than patched here.
      refreshConversations();
    } else {
      renderHistory();
    }
  }

  function renderHistory() {
    el.history.innerHTML = "";
    if (!state.conversations.length) {
      el.history.appendChild(elFrom("div", "history-empty",
        state.user
          ? "Your conversations will appear here. They are kept with your account."
          : "Your conversations will appear here."));
      return;
    }
    state.conversations.forEach(function (item) {
      var row = elFrom("div", "history-row" +
        (item.id === state.sessionId ? " active" : ""));
      var button = elFrom("button", "history-item", escapeHtml(item.title));
      button.type = "button";
      button.addEventListener("click", function () { openConversation(item.id); });
      if (item.turns) {
        var count = elFrom("span", "history-count", item.turns + (item.turns === 1 ? " turn" : " turns"));
        row.appendChild(button);
        row.appendChild(count);
      } else {
        row.appendChild(button);
      }
      var remove = elFrom("button", "history-delete", "&#10005;");
      remove.type = "button";
      remove.title = "Delete this chat";
      remove.setAttribute("aria-label", "Delete this chat");
      remove.addEventListener("click", function (event) {
        event.stopPropagation();
        deleteConversation(item.id);
      });
      row.appendChild(remove);
      el.history.appendChild(row);
    });
    var clear = elFrom("button", "history-clear", "Delete all chats");
    clear.type = "button";
    clear.addEventListener("click", function () {
      if (window.confirm("Delete all your chats?")) { deleteAllConversations(); }
    });
    el.history.appendChild(clear);
  }

  function forgetOnServer(id) {
    // **One endpoint is enough.**  "/chat/history" forgets the
    // conversation in the service's memory *and* in the student's
    // account, so it is the one that has to be asked -- and it works
    // for a signed-out student too, whose chat lives in the browser.
    return api("/chat/history?session_id=" + encodeURIComponent(id), {
      method: "DELETE"
    });
  }

  function deleteConversation(id) {
    // **The server is asked first, and the entry goes when it says
    // so.**  The entry used to go from the sidebar straight away and
    // the delete was fired and forgotten: when the server refused it,
    // the chat came back on the next refresh and nothing was said.
    forgetOnServer(id)
      .then(function () {
        forgetInTheBrowser(id);
        // An answer that is still on its way belongs to a chat that is
        // gone: it is not let through, and the service is told not to
        // write it back.
        if (state.abort && state.abortSession === id) {
          try { state.abort.abort(); } catch (e) { /* the stream is already over */ }
          state.abort = null;
          state.abortSession = "";
        }
        if (id === state.sessionId) { newChat(); } else { renderHistory(); }
      })
      .catch(function (error) {
        showStatus("The chat could not be deleted: " +
          (error && error.message ? error.message : error));
      });
  }

  function forgetInTheBrowser(id) {
    // The browser's own list is cleaned as well.  A chat made while
    // signed out lives there, and deleting it while signed in left the
    // copy alone -- so signing out brought the chat back, and the
    // server had never heard of it.
    // The chat is remembered as deleted, so that an answer that was
    // already on its way does not put it back into the list when it
    // arrives.
    state.deleted[id] = true;
    state.conversations = state.conversations.filter(function (c) { return c.id !== id; });
    try {
      var mine = JSON.parse(localStorage.getItem("campuspu.conversations") || "[]");
      localStorage.setItem("campuspu.conversations", JSON.stringify(mine.filter(function (c) {
        return c.id !== id;
      })));
    } catch (e) { /* private mode; the list in the page is still right */ }
    saveConversations();
  }

  function deleteAllConversations() {
    // Every chat is asked for, one at a time, and the list goes when
    // they have all answered.
    var ids = state.conversations.map(function (c) { return c.id; });
    // An answer that is still on its way belongs to a chat that is
    // going: it is stopped, so it is not written back over the list
    // that is about to be emptied.
    if (state.abort) {
      try { state.abort.abort(); } catch (e) { /* the stream is already over */ }
      state.abort = null;
      state.abortSession = "";
    }
    Promise.all(ids.map(function (id) { return forgetOnServer(id); }))
      .then(function () {
        ids.forEach(function (id) { state.deleted[id] = true; });
        state.conversations = [];
        saveConversations();
        newChat();
      })
      .catch(function (error) {
        showStatus("The chats could not be deleted: " +
          (error && error.message ? error.message : error));
      });
  }

  function openConversation(id) {
    state.sessionId = id;
    updateQueueStatus();
    el.thread.innerHTML = "";
    state.sources = [];
    // The chips belong to the chat that is open, so they are asked
    // for again.
    loadSuggestions(id);
    fetch("/chat/history?session_id=" + encodeURIComponent(id))
      .then(function (r) { return r.json(); })
      .then(function (data) {
        (data.turns || []).forEach(function (turn) {
          addUserMessage(turn.question, turn.question_at, true);
          var bot = addBotMessage(turn.answer_at, true);
          bot.body.innerHTML = renderAnswer(turn.answer || "");
          bot.tag.textContent = turn.refused ? "not in the corpus" : "answered";
          if (turn.sources && turn.sources.length) {
            state.sources = turn.sources;
            renderSources(bot.body, turn.sources, false);
          }
        });
        renderHistory();
        updateQueueStatus();
        scrollToEnd();
        // This is a replay: the student has opened an old chat to
        // read it again.  PUPA shows them the answer in it, exactly
        // as she does when an answer arrives.
        var answers = el.thread.querySelectorAll(".msg-bot .answer");
        if (answers.length) {
          var lastAnswer = answers[answers.length - 1];
          setTimeout(function () { pupa.pointAt(lastAnswer); }, 300);
        }
        runNextQueuedQuestion();
      })
      .catch(function () { /* the conversation is simply not there any more */ });
    el.sidebar.classList.remove("open");
    el.scrim.classList.remove("on");
  }

  function newChat() {
    state.sessionId = uid();
    updateQueueStatus();
    state.sources = [];
    state.weak = {};
    // The answer she was showing is gone, so the pointer goes too.
    pupa.unpoint();
    el.thread.innerHTML = "";
    el.thread.appendChild(el.welcome);
    el.welcome.hidden = false;
    renderHistory();
    el.input.focus();
  }

  // ── the AI model: paste a Gemini API key ─────────────────
  function openModelPanel() {
    openDrawer("Settings", "AI model");
    var body = elFrom("div", "account");
    var status = elFrom("div", "account-note", "Checking...");
    body.appendChild(status);

    var form = elFrom("form", "account-form");
    var key = field("Gemini API key", "geminiKey", "password", "Paste your key here (AIza... or AQ....)");
    var message = elFrom("div", "account-message");
    form.appendChild(key.label);
    form.appendChild(key.input);
    form.appendChild(message);

    var row = elFrom("div", "correction-row");
    var save = elFrom("button", "mini-btn primary", "Save and use Gemini");
    save.type = "submit";
    var remove = elFrom("button", "mini-btn", "Remove key");
    remove.type = "button";
    remove.hidden = true;
    row.appendChild(save);
    row.appendChild(remove);
    form.appendChild(row);
    body.appendChild(form);
    body.appendChild(elFrom("div", "account-note",
      'Get a free key at <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener">aistudio.google.com/apikey</a>. ' +
      "The key is stored encrypted on this computer and is never shown again. " +
      "While it is on, your questions and the passages found for them are sent to Google."));
    el.drawerBody.appendChild(body);

    function paint(data) {
      if (data.gemini_configured) {
        status.innerHTML = "Answers come from <strong>Google Gemini</strong> (" +
          escapeHtml(data.gemini_model) + ").";
      } else {
        status.textContent = "Answers come from the offline grounded fallback, which quotes the " +
          "documents it finds. Paste a Gemini API key to have Google write them instead.";
      }
      remove.hidden = !data.gemini_saved_here;
    }

    api("/settings/llm").then(paint).catch(function () { status.textContent = ""; });

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      message.textContent = "Checking the key with Google...";
      save.disabled = true;
      api("/settings/llm", { method: "PUT", body: { api_key: key.input.value.trim() } })
        .then(function (data) {
          key.input.value = "";
          message.textContent = "Saved. Gemini is answering now.";
          paint(data);
          loadCorpusStatus();
        })
        .catch(function (error) { message.textContent = error.message; })
        .then(function () { save.disabled = false; });
    });

    remove.addEventListener("click", function () {
      api("/settings/llm", { method: "DELETE" }).then(function (data) {
        message.textContent = "Key removed.";
        paint(data);
        loadCorpusStatus();
      });
    });
  }

  var modelBtn = document.getElementById("modelBtn");
  if (modelBtn) modelBtn.addEventListener("click", openModelPanel);

  // ── what PUPA notices ─────────────────────────────────────
  //
  // Two watchers, both of them quiet until there is something to say.
  //
  // The first watches the student's own accounts: work that is about to
  // be due, a message that has not been read.  The server gives each
  // notice out once, so the same deadline is not announced twice.
  //
  // The second watches the corpus: a document the student gave, a page
  // she fetched, a correction the student taught her.  When the number
  // of documents goes up, she says so -- because "learning" that the
  // student cannot see is not learning, it is a claim.
  var learn = {
    notices: { documents: 0 },
    timers: []
  };

  // When the student comes back to the tab, the cards are asked for
  // again: the ones they left behind are not the ones that are there
  // now.
  document.addEventListener("visibilitychange", function () {
    if (document.hidden) return;
    if (!el.drawer || !el.drawer.classList.contains("open")) return;
    if (el.drawerTitle.textContent !== "What she knows about you") return;
    openPupaPanel();
  });

  // -- is it working? ----------------------------------------
  //
  // The question a student has while an assistant is quiet is not "is it
  // answering well" but "is it still there".  The service answers that
  // on /api/live: what it read, when it read it, and how many passes it
  // has made.  The bar says what it hears, in words, with the clock.
  //
  // It reports per-source freshness and update paths; polling the status
  // does not make remote sources real-time. It stops when the page is
  // hidden, because a pulse nobody is looking at is paint spent on nothing.
  var liveTimer = null;

  function agoLabel(seconds) {
    if (seconds === null || seconds === undefined) return "";
    if (seconds < 60) return Math.max(0, Math.round(seconds)) + "s ago";
    var minutes = Math.round(seconds / 60);
    if (minutes < 60) return minutes + "m ago";
    var hours = Math.round(minutes / 60);
    if (hours < 24) return hours + "h ago";
    return Math.round(hours / 24) + "d ago";
  }

  function pollLive() {
    if (document.hidden) return;
    if (!el.liveBar) return;
    fetch("/api/live", { headers: { Accept: "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        el.liveBar.hidden = false;
        var live = !!data.live;
        el.liveBar.classList.toggle("live", live);
        el.liveBar.classList.toggle("stale", !live);
        // The words carry the fact and the dot carries the feeling.  A
        // student who cannot see the dot still reads the sentence.
        var worker = data.worker_live ? "background worker running" :
          "background worker not recently active";
        if (live) {
          var age = agoLabel(data.last_read_seconds_ago);
          el.liveText.textContent = age ? "some sources live " + age : "some sources live";
          var modes = data.modes || {};
          var sourceStatus = data.sources || {};
          var updatePaths = Object.keys(modes).map(function (name) {
            var info = sourceStatus[name] || {};
            var cadence = Number(info.interval_seconds || 0);
            return name + ": " + modes[name] +
              (cadence > 0 ? " (background " + Math.round(cadence) + "s)" : "");
          }).join("; ");
          el.liveBar.title =
            "At least one source was successfully read " + (age || "just now") +
            ". The background worker is " + (data.worker_live ? "running" : "not recently active") +
            ". This does not mean every source is current. Update paths: " +
            (updatePaths || "source-specific polling and question-time refresh") + ".";
        } else {
          var why = data.reason || (data.last_read_seconds_ago !== null &&
            data.last_read_seconds_ago !== undefined
            ? "last successful source read " + agoLabel(data.last_read_seconds_ago)
            : "no successful source read yet");
          el.liveText.textContent = why;
          el.liveBar.title =
            "The source data is not recently confirmed: " + why +
            ". The " + worker + ".";
        }
      })
      .catch(function () {
        // The service is not answering.  That is worth saying rather
        // than leaving a green dot on a page nobody is reading.
        if (!el.liveBar) return;
        el.liveBar.hidden = false;
        el.liveBar.classList.remove("live");
        el.liveBar.classList.add("stale");
        el.liveText.textContent = "offline";
        el.liveBar.title = "The service is not answering.";
      });
  }

  function watchLive() {
    if (liveTimer) return;
    // Half the reading interval, so the answer is never more than one
    // read behind and a stop is seen within a couple of seconds.
    liveTimer = setInterval(pollLive, 5000);
    setTimeout(pollLive, 1200);
  }

  function watchForNotices() {
    if (learn.timers.length) return;
    // A message that arrives in a group is a question that is being
    // asked now, and not in a minute and a half.
    learn.timers.push(setInterval(pollNotices, 30000));
    // The questions under the box are written by the model from the
    // student's own record, so they are asked for again now and then:
    // what the student needs this week is not what they needed last
    // week.
    learn.timers.push(setInterval(loadSuggestions, 120000));
    learn.timers.push(setInterval(pollCorpus, 60000));
    learn.timers.push(setInterval(pollActivity, 120000));
    learn.timers.push(setInterval(pollSurprise, 1800000));
    setTimeout(pollNotices, 5000);
    setTimeout(pollCorpus, 5000);
    setTimeout(pollActivity, 9000);
    setTimeout(pollSurprise, 12000);
    // The bar is started here and not behind a click, because "is it
    // working" is the question asked before anything is asked of it.
    watchLive();
  }

  // What PUPA has been reading, in her own words.
  //
  // She pulls from every connector all day, and a student who cannot
  // see that has no way of telling a quiet assistant from a broken one.
  // The server gives each thing out **once**, so this says what changed
  // and then stops saying it.
  function pollActivity() {
    if (document.hidden) return;
    fetch("/api/pupa/announcements", { headers: { Accept: "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        (data.announcements || []).forEach(function (item) {
          pupa.setState("happy");
          pupa.say(item.text, 7000);
          addPupaMessage("**" + (item.title || "PUPA") + "** " + item.text);
        });
      })
      .catch(function () { /* the service is not answering; there is nothing to say */ });
  }

  // The surprise.
  //
  // PUPA does something small on her own now and then.  Whatever she
  // brings is either a true thing about the student's own data or a
  // drawing of a cat, so it can never be wrong.  The server decides
  // when: once a day, and never the same surprise twice in a row.
  //
  // The student can ask for one -- "@pupa surprise" -- and that one does
  // not use up the day's.
  function pollSurprise(fresh) {
    if (!fresh && document.hidden) return;
    var url = "/api/pupa/surprise" + (fresh ? "?fresh=1" : "");
    fetch(url, { headers: { Accept: "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (!data.available || !data.surprise) return;
        var found = data.surprise;
        var text = "**" + (found.title || "PUPA") + "** " + found.text;
        if (found.art) text += "\n\n" + found.art;
        pupa.setState("happy");
        pupa.say(found.text, 8000);
        addPupaMessage(text);
        if (found.art_kind === "gift" || found.art_kind === "confetti") {
          pupa.setState("dancing");
          setTimeout(function () { pupa.setState("idle"); }, 4200);
        }
      })
      .catch(function () { /* the service is not answering; there is nothing to show */ });
  }

  // ── PUPA's panel ─────────────────────────────────────────────
  //
  // What she knows about the student, the reminders that are waiting,
  // what is worth attention right now, and the conversations she has
  // kept.  It is one call, so the panel and the page cannot disagree
  // about any of it.
  function openPupaPanel() {
    if (!state.user) {
      openAccountPanel();
      return;
    }
    openDrawer("PUPA", "What she knows about you");
    var body = elFrom("div", "pupa-panel");
    body.appendChild(elFrom("div", "pupa-empty", "Loading..."));
    el.drawerBody.appendChild(body);
    fetch("/api/pupa/panel", { headers: { Accept: "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        renderPupaPanel(data);
        startThePanelRefresh();
      })
      .catch(function () {
        el.drawerBody.innerHTML = "";
        el.drawerBody.appendChild(
          elFrom("div", "pupa-empty", "The service is not answering.")
        );
      });
  }

  // The panel keeps itself up to date while it is open.
  //
  // What matters now is not the same thing at nine in the morning as it
  // is at nine at night: work that was due this week becomes work that
  // is due today, and a message that arrives while the drawer is open
  // is a thing the student needs to see.  So the panel is asked again
  // every two minutes, and the cards are redrawn in place.
  var panelTimer = null;

  function stopThePanelRefresh() {
    if (panelTimer) {
      window.clearInterval(panelTimer);
      panelTimer = null;
    }
  }

  function startThePanelRefresh() {
    stopThePanelRefresh();
    panelTimer = window.setInterval(function () {
      if (!el.drawer.classList.contains("open")) {
        stopThePanelRefresh();
        return;
      }
      fetch("/api/pupa/panel", { headers: { Accept: "application/json" } })
        .then(function (r) { return r.json(); })
        .then(function (data) { renderPupaPanel(data); })
        .catch(function () { /* the service is not answering; the panel stays as it is */ });
    }, 120000);
  }

  function renderPupaPanel(data) {
    el.drawerBody.innerHTML = "";
    var body = elFrom("div", "pupa-panel");

    // What she knows about the student.
    var about = elFrom("div", "pupa-block");
    about.appendChild(elFrom("div", "pupa-block-head", "What I know about you"));
    var facts = data.profile || [];
    if (!facts.length) {
      about.appendChild(elFrom("div", "pupa-empty",
        "Nothing yet. Tell me -- \u201cremember my name is Rasel\u201d -- and I will keep it."));
    } else {
      facts.forEach(function (fact) {
        // Every fact can be taken back on its own: a student who has
        // told PUPA three things does not want to lose the other two
        // because one of them was a mistake.
        var item = elFrom("div", "pupa-item pupa-reminder");
        var text = elFrom("div", "pupa-reminder-body");
        text.appendChild(elFrom("strong", null, escapeHtml(fact.key)));
        text.appendChild(document.createTextNode(" is " + escapeHtml(fact.value)));
        item.appendChild(text);
        var drop = elFrom("button", "mini-btn", "Forget");
        drop.type = "button";
        drop.addEventListener("click", function () {
          api("/api/profile?key=" + encodeURIComponent(fact.key), { method: "DELETE" })
            .then(function () { openPupaPanel(); })
            .catch(function () { /* the service is not answering */ });
        });
        item.appendChild(drop);
        about.appendChild(item);
      });
    }
    body.appendChild(about);

    // The reminders.
    var reminders = elFrom("div", "pupa-block");
    reminders.appendChild(elFrom("div", "pupa-block-head", "Your reminders"));
    var waiting = (data.reminders || []).filter(function (item) { return !item.done; });
    if (!waiting.length) {
      reminders.appendChild(elFrom("div", "pupa-empty",
        "No reminders are waiting. Set one below."));
    } else {
      waiting.forEach(function (reminder) {
        var row = elFrom("div", "pupa-item pupa-reminder");
        var text = elFrom("div", "pupa-reminder-body");
        text.appendChild(elFrom("strong", null, escapeHtml(reminder.text)));
        text.appendChild(elFrom("div", "pupa-when", escapeHtml(momentOf(reminder.at))));
        row.appendChild(text);
        var drop = elFrom("button", "mini-btn", "Forget");
        drop.type = "button";
        drop.addEventListener("click", function () {
          api("/api/reminders/" + encodeURIComponent(reminder.id), { method: "DELETE" })
            .then(function () { openPupaPanel(); })
            .catch(function () { /* the service is not answering */ });
        });
        row.appendChild(drop);
        reminders.appendChild(row);
      });
    }
    reminders.appendChild(reminderForm());
    body.appendChild(reminders);

    // What is worth attention.
    var important = elFrom("div", "pupa-block");
    important.appendChild(elFrom("div", "pupa-block-head", "What matters right now"));
    var items = data.important || [];
    if (!items.length) {
      important.appendChild(elFrom("div", "pupa-empty",
        "Nothing stands out -- no deadline, no exam and no notice in your " +
        "classrooms or your groups."));
    } else {
      items.slice(0, 8).forEach(function (item) {
        var row = elFrom("div", "pupa-item");
        row.appendChild(elFrom("strong", null, escapeHtml(item.title)));
        if (item.why) {
          row.appendChild(elFrom("div", "pupa-why", escapeHtml(item.why)));
        }
        // Every item says where it is.  A line the student cannot open
        // is a line the student has to go and look for.
        if (item.link) {
          var open = elFrom("a", "pupa-link", "open it");
          open.href = item.link;
          open.target = "_blank";
          open.rel = "noopener";
          row.appendChild(open);
        }
        important.appendChild(row);
      });
      if (items.length > 8) {
        important.appendChild(elFrom("div", "pupa-empty",
          "...and " + (items.length - 8) + " more. Say show all to see " +
          "every one of them."));
      }
    }
    body.appendChild(important);

    // The chats she has kept.
    var chats = elFrom("div", "pupa-block");
    chats.appendChild(elFrom("div", "pupa-block-head", "Earlier chats"));
    var kept = data.chats || [];
    if (!kept.length) {
      chats.appendChild(elFrom("div", "pupa-empty", "There are no earlier chats yet."));
    } else {
      kept.slice(0, 8).forEach(function (chat) {
        // A chat can be deleted from here as well as from the sidebar.
        var row = elFrom("div", "pupa-item pupa-reminder");
        var text = elFrom("div", "pupa-reminder-body");
        text.appendChild(elFrom("strong", null, escapeHtml(chat.title || "(no title)")));
        row.appendChild(text);
        var drop = elFrom("button", "mini-btn", "Delete");
        drop.type = "button";
        drop.addEventListener("click", function () {
          deleteConversation(chat.id);
          openPupaPanel();
        });
        row.appendChild(drop);
        chats.appendChild(row);
      });
    }
    body.appendChild(chats);

    el.drawerBody.appendChild(body);
  }

  // A moment, as a student reads it.
  function momentOf(stamp) {
    var when = new Date(Number(stamp) * 1000);
    if (isNaN(when.getTime())) return "no time";
    return when.toLocaleString(undefined, {
      day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit"
    });
  }

  // The form that sets a reminder.
  function reminderForm() {
    var form = elFrom("form", "account-form");
    var what = field("Remind me to", "pupaRemindWhat", "text",
      "submit the ENG 105 assignment");
    var when = field("When", "pupaRemindWhen", "text", "tomorrow at 11");
    var message = elFrom("div", "account-message");
    form.appendChild(what.label);
    form.appendChild(what.input);
    form.appendChild(when.label);
    form.appendChild(when.input);
    form.appendChild(message);
    var row = elFrom("div", "correction-row");
    var set = elFrom("button", "mini-btn primary", "Set the reminder");
    set.type = "submit";
    row.appendChild(set);
    form.appendChild(row);
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      message.textContent = "";
      set.disabled = true;
      api("/api/reminders", {
        method: "POST",
        body: { text: what.input.value.trim(), when: when.input.value.trim() }
      })
        .then(function (data) {
          what.input.value = "";
          when.input.value = "";
          if (data && data.detail) message.textContent = data.detail;
          openPupaPanel();
        })
        .catch(function (error) {
          // The service's own words are the best answer here: "tell me
          // when" is better than "something went wrong".
          message.textContent =
            (error && error.message) || "The reminder could not be set.";
          set.disabled = false;
        });
    });
    return form;
  }

  function pollNotices() {
    if (document.hidden) return;
    fetch("/api/commands/notices", { headers: { Accept: "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        (data.notices || []).forEach(announce);
      })
      .catch(function () { /* the service is not answering; there is nothing to say */ });
  }

  function announce(notice) {
    pupa.setState("happy");
    pupa.say(notice.title + " " + notice.text, 7000);
    addPupaMessage("**" + notice.title + "** " + notice.text);
    desktopNotice(notice);
  }

  function desktopNotice(notice) {
    if (!("Notification" in window) || Notification.permission !== "granted") return;
    try {
      var note = new Notification("CAMPUS.PU — " + notice.title, {
        body: notice.text,
        tag: notice.title
      });
      // A notification that is about a link opens the link.  "A class
      // meeting has been posted" is only useful if the student can get
      // to it, and a notification that only says there is one is a
      // notification the student has to go and look for.
      var url = notice.url || "";
      note.onclick = function () {
        window.focus();
        if (url) window.open(url, "_blank", "noopener");
      };
    } catch (e) { /* the browser said no, and that is allowed */ }
  }

  // The desktop notification is only ever asked for from a click, and
  // only when the student says yes.
  function askForNotifications() {
    if (!("Notification" in window)) return;
    if (Notification.permission === "granted") return;
    Notification.requestPermission().catch(function () { /* refused */ });
  }

  function pollCorpus() {
    fetch("/health").then(function (r) { return r.json(); }).then(function (data) {
      if (!data.indexed) return;
      var corpus = data.corpus || {};
      var count = corpus.documents || 0;
      var known = learn.notices.documents;
      learn.notices.documents = count;
      el.corpusStat.textContent = count + " documents · " + (corpus.chunks || 0) + " passages indexed";
      if (known && count > known) {
        var added = count - known;
        var word = added === 1 ? "document" : "documents";
        pupa.setState("happy");
        pupa.say("I have read " + added + " new " + word + ".", 6000);
        addPupaMessage(
          "I have read **" + added + " new " + word + "** and I can answer from " +
          "them now."
        );
      }
    }).catch(function () { /* the service is not answering */ });
  }

  // ── corpus status ────────────────────────────────────────
  function loadCorpusStatus() {
    fetch("/health").then(function (r) { return r.json(); }).then(function (data) {
      var corpus = data.corpus || {};
      if (data.indexed) {
        el.corpusStat.textContent = corpus.documents + " documents · " + corpus.chunks + " passages indexed";
        learn.notices.documents = corpus.documents || 0;
      } else {
        el.corpusStat.textContent = "the corpus has not been indexed yet";
      }

      // The fallback can only quote the corpus.  It cannot hallucinate,
      // which is a good property, but it is not the same product as a
      // model that can read the passages and answer, and the student
      // should be able to see which one is running.
      if (data.provider === "extractive") {
        state.modeLabel = "fallback mode — no Gemini key is set";
        state.modeKind = "warn";
        showStatus(state.modeLabel, state.modeKind);
      } else if (data.provider && data.provider !== "unknown") {
        state.modeLabel = data.model ? data.provider + " · " + data.model : data.provider;
        state.modeKind = "";
        showStatus(state.modeLabel);
      }
    }).catch(function () {
      el.corpusStat.textContent = "the service is not answering";
    });
  }

  // ── the account and the personal record ─────────────────
  //
  // The corpus is public: anybody can ask a question about the
  // university without an account.  What needs an account is *your*
  // record -- your attendance, your results, your coursework -- so the
  // panel is opened from the top bar and shows either the sign-in form
  // or the account.

  function api(path, options) {
    options = options || {};
    var init = { method: options.method || "GET", headers: {} };
    if (options.body) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(options.body);
    }
    return fetch(path, init).then(function (response) {
      return response.text().then(function (raw) {
        var data = {};
        if (raw) {
          try {
            data = JSON.parse(raw);
          } catch (e) {
            // The service answered, and what it answered was not
            // CAMPUS.PU.  That happens when something else has taken
            // the port, and it is worth saying so.
            throw new Error(
              "This address is answering, but it is not CAMPUS.PU. " +
              "Another program may have taken the port."
            );
          }
        }
        if (response.status === 401) {
          // The cookie that said this browser was let in has run out,
          // or the password was changed while it was open.  Either way
          // the gate comes back, and the reason is said.
          //
          // **Which gate.**  The service has two answers for a 401.  A
          // service that is behind an access password says so in its
          // own words; a student whose *session* has expired gets a
          // different one -- "that email address and password do not
          // match an account" -- and showing the access-password gate
          // for that made the student think the service wanted a
          // password they had never set.  The account gate is the one
          // that asks for their own address and password, so it is
          // what a session that ran out comes back to.
          var detail401 = data && data.detail ? String(data.detail) : "";
          if (detail401.indexOf("password") !== -1 || detail401.indexOf("account") !== -1) {
            // The student's session ran out, not the service's door:
            // the sign-in gate is what comes back, with the reason.
            state.user = null;
            paintAccount();
            openTheGate();
            pupa.say("Your session has run out -- sign in again and I will read your record again.", 6000);
            throw new Error("Your session has run out. Sign in again.");
          }
          showTheAccessGate("This service is behind a password.");
          throw new Error("This service is behind a password.");
        }
        if (!response.ok) {
          var detail = data && data.detail ? data.detail : "something went wrong";
          throw new Error(detail);
        }
        return data;
      });
    }).catch(function (error) {
      // "Failed to fetch" tells the student nothing they can act on, and
      // it is what the browser says when the service has stopped.  So
      // it is turned into the one thing that helps: what to do.
      if (error && error.message === "Failed to fetch") {
        throw new Error(
          "CAMPUS.PU is not answering. The service may have stopped -- " +
          "start it again with run_campus_pu.bat and try once more."
        );
      }
      throw error;
    });
  }

  // **Which service is this?**  A student with more than one copy on the
  // machine cannot tell them apart from the page: the page is the same
  // in all of them.  The service knows where it lives, so it says, and
  // the gate says it too -- a sign-in to the wrong copy gives an account
  // that is not the student's own.
  function showWhereTheServiceIs() {
    api("/api").then(function (data) {
      var where = data.where || {};
      var root = String(where.root || "");
      var port = where.port ? ":" + where.port : "";
      var name = root ? root.split(/[\\/]/).filter(Boolean).pop() : "";
      var text = "This is the CAMPUS.PU service" +
        (port ? " on port " + where.port : "") +
        (name ? " (" + name + ")" : "") +
        (root ? " -- " + root : "") + ".";
      var places = document.querySelectorAll("[data-service-where]");
      for (var i = 0; i < places.length; i++) {
        places[i].textContent = text;
      }
    }).catch(function () {
      // The service cannot say where it is when it is not answering.
      // The sign-in message says that instead.
    });
  }

  function notice(kind, text) {
    return elFrom("div", "notice notice-" + kind,
      '<span class="notice-label">' + (kind === "warn" ? "Check this" : "Account") +
      "</span>" + escapeHtml(text));
  }

  function loadAccount() {
    return api("/me").then(function (data) {
      state.user = data.signed_in ? data.user : null;
      state.connectors = data.connectors || {};
      paintAccount();
      // The chat list belongs to the account when there is one, so it
      // is read again on every change of who is signed in.
      loadConversations();
      renderHistory();
      // A notification that was clicked carries "#pupa" in its address,
      // and the panel is where the thing the notice was about is on the
      // list.
      if (window.location.hash === "#pupa" && state.user) {
        openPupaPanel();
      }
      return data;
    }).catch(function () {
      state.user = null;
      paintAccount();
    });
  }

  // The list of the students on this machine is gone: there is one
  // student on this machine, and what a student has more than one of
  // is their Google account.  The connections are read with
  // loadAccount() and are shown in the panel.

  function paintAccount() {
    var user = state.user;
    if (user) {
      el.accountBtn.textContent = user.name;
      el.sidebarName.textContent = user.name;
      el.sidebarRole.textContent = user.email;
      el.sidebarAvatar.textContent = (user.name || "?").charAt(0).toUpperCase();
      el.sidebarAvatar.classList.add("on");
    } else {
      el.accountBtn.textContent = "Sign in";
      el.sidebarName.textContent = "Sign in";
      el.sidebarRole.textContent = "to use your own record";
      el.sidebarAvatar.textContent = "?";
      el.sidebarAvatar.classList.remove("on");
    }
    paintGate();
    renderPersonalChips();
  }

  // The gate.
  //
  // The app asks for an account before anything can be asked, so the
  // composer is only there for somebody who is signed in, and the
  // welcome screen keeps only the list of what she can answer.
  function paintGate() {
    var signedIn = !!state.user;
    if (el.gate) el.gate.hidden = signedIn;
    if (el.welcome) el.welcome.classList.toggle("signed-out", !signedIn);
    // **The login panel is the login and nothing else.**  There is no
    // sidebar beside it and no list of what she can answer under it:
    // the student has come to sign in, and the page says so and nothing
    // more.
    if (el.app) el.app.classList.toggle("signed-out", !signedIn);
    // A service behind a password has no composer either: the page is
    // waiting to be let in, and the sign-in box is not what is wanted
    // yet.
    if (state.accessNeeded) return;
    if (el.composerWrap) el.composerWrap.hidden = !signedIn;
    if (el.palette) el.palette.hidden = !signedIn;
    if (signedIn) {
      if (!state.greeted) {
        state.greeted = true;
        greetStudent(state.user.name);
      }
    } else {
      state.greeted = false;
      // The opening.  PUPA comes first and the boxes come after her.
      openTheGate();
    }
  }

  // The opening.
  //
  // **PUPA comes first.**  She walks into the room and says hello, and
  // only then do the boxes the student has to fill in come down.  A
  // sign-in box that is already there before anything has said hello
  // is a form, and a form is not a welcome.
  //
  // It happens once.  A student who signs out and comes back finds the
  // boxes where they were, because she has already said hello.
  var openingTimer = null;
  var pupaTimer = null;
  var closingTimer = null;

  function openTheGate() {
    if (!el.gate) return;
    if (state.opened) return;
    state.opened = true;
    el.gate.classList.add("opening");

    // She comes in, and she says hello.
    pupa.setCostume("welcome");
    pupa.setState("waving");
    pupa.say("Hello. I am PUPA \u2014 sign in and I will answer for you.", 5200);
    if (el.pupa) {
      el.pupa.classList.add("is-entering");
      if (pupaTimer) clearTimeout(pupaTimer);
      pupaTimer = setTimeout(function () {
        pupaTimer = null;
        if (!el.pupa) return;
        el.pupa.classList.remove("is-entering");
      }, 1100);
    }

    // And then the boxes come in, one after the other.
    //
    // A student who has asked the machine for less movement gets the
    // boxes at once.  The opening is a welcome and not a thing to
    // insist on.
    var calm = !!(window.matchMedia
      && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    if (openingTimer) clearTimeout(openingTimer);
    openingTimer = setTimeout(function () {
      openingTimer = null;
      if (!el.gate) return;
      el.gate.classList.remove("opening");
      el.gate.classList.add("opened");
    }, calm ? 60 : 1400);

    // **And then the opening is over.**  The hat comes off, the wave
    // stops, and she goes back to the floor that is hers.
    //
    // A cat in a party hat in the middle of the screen is the opening,
    // and the opening is over.  Left standing there she would be in
    // front of the conversation for ever, waving at nobody.
    if (closingTimer) clearTimeout(closingTimer);
    closingTimer = setTimeout(function () {
      closingTimer = null;
      // A student who has signed in in the meantime is being greeted
      // properly, and that greeting puts the hat on for its own time.
      if (state.user) return;
      pupa.setCostume(outfitForTheDay());
      pupa.setState("idle");
      pupa.goToTheFloor();
    }, calm ? 600 : 6000);
  }

  // The greeting.  A new student is met by PUPA in her party hat, and
  // she says hello by name before she says anything else.
  var greetTimer = null;

  function greetStudent(name) {
    pupa.setCostume("welcome");
    pupa.setState("happy");
    pupa.say("Hello, " + name + ". I am PUPA \u2014 ask me anything.", 5200);
    if (greetTimer) clearTimeout(greetTimer);
    greetTimer = setTimeout(function () {
      pupa.setCostume(outfitForTheDay());
    }, 9000);
  }

  // The chips in the welcome screen: the questions a student can ask
  // about *their own* record.  They only appear once somebody is signed
  // in, because without an account there is no own record to ask about.
  var PERSONAL_QUESTIONS = [
    ["How much have I missed so far?", "attendance"],
    ["What are my results so far?", "results"],
    ["What classes do I have today?", "schedule"],
    ["What assignments are due this week?", "coursework"]
  ];

  function renderPersonalChips() {
    if (!el.personalChips) return;
    el.personalChips.innerHTML = "";
    if (!state.user) {
      el.personalStrip.hidden = true;
      return;
    }
    var connected = [];
    if (state.connectors && state.connectors.sims && state.connectors.sims.connected) {
      connected.push("SIMS");
    }
    if (state.connectors && state.connectors.google && state.connectors.google.connected) {
      connected.push("Classroom");
    }
    if (state.connectors && state.connectors.website && state.connectors.website.connected) {
      connected.push("website");
    }
    if (state.connectors && state.connectors.facebook && state.connectors.facebook.connected) {
      connected.push("Facebook page");
    }
    el.personalStrip.hidden = false;
    PERSONAL_QUESTIONS.forEach(function (pair) {
      var button = elFrom("button", "personal-chip");
      button.type = "button";
      button.innerHTML = "<span>" + escapeHtml(pair[0]) + "</span>";
      button.addEventListener("click", function () {
        send(pair[0], false);
      });
      el.personalChips.appendChild(button);
    });
    var note = elFrom("div", "personal-note");
    if (connected.length) {
      note.innerHTML = "Reading your " + escapeHtml(connected.join(" and ")) +
        " record. Every fact is cited back to the page it came from.";
    } else {
      note.innerHTML = "No record is connected yet. " +
        '<button class="link-btn" id="connectNow">Connect your SIMS account</button>' +
        " and the assistant can answer for you, not about you.";
    }
    el.personalChips.appendChild(note);
    var connect = document.getElementById("connectNow");
    if (connect) {
      connect.addEventListener("click", openAccountPanel);
    }
  }

  // ── the account panel ────────────────────────────────────

  function openDrawer(kicker, title) {
    // Any other drawer takes over, and the panel stops asking.
    stopThePanelRefresh();
    el.drawerKicker.textContent = kicker;
    el.drawerTitle.textContent = title;
    el.drawerBody.innerHTML = "";
    el.drawer.classList.add("open");
    el.scrim.classList.add("on");
  }

  function openAccountPanel() {
    if (state.user) {
      renderAccountPanel();
    } else {
      renderSignInPanel();
    }
  }

  function field(labelText, id, type, placeholder, value) {
    var label = elFrom("label", null, escapeHtml(labelText));
    label.setAttribute("for", id);
    var input = document.createElement("input");
    input.type = type || "text";
    input.id = id;
    input.name = id;
    if (placeholder) input.placeholder = placeholder;
    if (value) input.value = value;
    input.autocomplete = "off";
    return { label: label, input: input };
  }

  function textArea(labelText, id, placeholder, value) {
    // The list of pages to watch is several lines long, and a one-line
    // box for it would be a list nobody can read.
    var label = elFrom("label", null, escapeHtml(labelText));
    label.setAttribute("for", id);
    var input = document.createElement("textarea");
    input.id = id;
    input.name = id;
    input.rows = 4;
    if (placeholder) input.placeholder = placeholder;
    if (value) input.value = value;
    input.autocomplete = "off";
    return { label: label, input: input };
  }

  function renderSignInPanel() {
    openDrawer("Account", "Sign in to CAMPUS.PU");
    var body = elFrom("div", "account");

    var intro = elFrom("div", "account-note",
      "An account is what lets the assistant answer for <em>you</em>: your " +
      "attendance, your results, your schedule and your assignments. The " +
      "university's own documents are answered without one.");
    body.appendChild(intro);

    var form = elFrom("form", "account-form");
    var email = field("Email address", "signInEmail", "email", "you@pu.edu.bd");
    var password = field("Password", "signInPassword", "password", "••••••••");
    var message = elFrom("div", "account-message");

    form.appendChild(email.label);
    form.appendChild(email.input);
    form.appendChild(password.label);
    form.appendChild(password.input);
    form.appendChild(message);

    var row = elFrom("div", "correction-row");
    var signIn = elFrom("button", "mini-btn primary", "Sign in");
    signIn.type = "submit";
    var toSignUp = elFrom("button", "mini-btn", "Create an account");
    toSignUp.type = "button";
    row.appendChild(signIn);
    row.appendChild(toSignUp);
    form.appendChild(row);
    body.appendChild(form);

    var divider = elFrom("div", "account-divider", "or");
    body.appendChild(divider);
    body.appendChild(buildSignUpForm());
    // Which copy of CAMPUS.PU this is: a student with more than one on
    // the machine signs in to the wrong one otherwise, and finds an
    // account that is not theirs.
    var where = elFrom("div", "account-note small");
    where.setAttribute("data-service-where", "");
    body.appendChild(where);
    showWhereTheServiceIs();

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      message.textContent = "";
      signIn.disabled = true;
      api("/login", {
        method: "POST",
        body: { email: email.input.value.trim(), password: password.input.value }
      }).then(function (data) {
        state.user = data.user;
        paintAccount();
        renderAccountPanel();
      }).catch(function (error) {
        message.textContent = error.message;
        signIn.disabled = false;
      });
    });

    toSignUp.addEventListener("click", renderSignUpPanel);
    el.drawerBody.appendChild(body);
    email.input.focus();
  }

  function buildSignUpForm() {
    var wrap = elFrom("div", "account-signup");
    var heading = elFrom("h4", null, "Create an account");
    wrap.appendChild(heading);

    var form = elFrom("form", "account-form");
    var name = field("Your name", "signUpName", "text", "Soron");
    var email = field("Email address", "signUpEmail", "email", "you@pu.edu.bd");
    var password = field("Password", "signUpPassword", "password", "at least 8 characters");
    var simsUser = field("SIMS username", "signUpSimsUser", "text", "your SIMS username (optional)");
    var simsPass = field("SIMS password", "signUpSimsPass", "password", "your SIMS password (optional)");
    var message = elFrom("div", "account-message");

    [name, email, password, simsUser, simsPass].forEach(function (item) {
      form.appendChild(item.label);
      form.appendChild(item.input);
    });
    form.appendChild(message);

    var note = elFrom("div", "account-note small",
      "Your SIMS password is stored encrypted on this machine and is never " +
      "sent back to you. Without it the assistant still answers university " +
      "questions, but it cannot see your own record.");
    form.appendChild(note);

    var row = elFrom("div", "correction-row");
    var create = elFrom("button", "mini-btn primary", "Create account");
    create.type = "submit";
    row.appendChild(create);
    form.appendChild(row);
    wrap.appendChild(form);

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      message.textContent = "";
      create.disabled = true;
      api("/signup", {
        method: "POST",
        body: {
          name: name.input.value.trim(),
          email: email.input.value.trim(),
          password: password.input.value,
          sims_username: simsUser.input.value.trim(),
          sims_password: simsPass.input.value
        }
      }).then(function (data) {
        state.user = data.user;
        paintAccount();
        renderAccountPanel();
      }).catch(function (error) {
        message.textContent = error.message;
        create.disabled = false;
      });
    });

    return wrap;
  }

  function renderSignUpPanel() {
    openDrawer("Account", "Create your account");
    var body = elFrom("div", "account");
    var intro = elFrom("div", "account-note",
      "Your account is yours alone: your record is read with your own " +
      "credentials, and no other account can reach it.");
    body.appendChild(intro);
    body.appendChild(buildSignUpForm());
    el.drawerBody.appendChild(body);
  }

  // The sign-in that happens in a browser window.
  //
  // Google may ask the student for a captcha or a verification code,
  // and only a person can answer that.  So the card watches the
  // connector list and says what the window is doing, and stops
  // watching when the sign-in is over -- one way or the other.
  var googleSigninTimer = null;

  // Watch a sign-in that is going on in a browser.
  //
  // A student can have more than one Google account, and each of them
  // is signed in on its own, so the record that says how a sign-in is
  // going belongs to the account it is about.  The address says which
  // one; without one the first account is watched.
  function watchGoogleSignIn(address) {
    if (googleSigninTimer) clearInterval(googleSigninTimer);
    googleSigninTimer = setInterval(function () {
      api("/me/connectors")
        .then(function (data) {
          var google = (data.connectors || {}).google || {};
          var signin = google.signin || {};
          var accounts = google.accounts || [];
          for (var i = 0; i < accounts.length; i++) {
            if (accounts[i].account === address) {
              signin = accounts[i].signin || signin;
              break;
            }
          }
          if (signin.status === "running") return;
          if (googleSigninTimer) {
            clearInterval(googleSigninTimer);
            googleSigninTimer = null;
          }
          loadAccount().then(function () {
            renderAccountPanel();
          });
        })
        .catch(function () { /* the service is not answering; try again */ });
    }, 2500);
  }

  // What the card says about a sign-in that is going on, or that failed.
  //
  // It takes the record of the sign-in and not the connector, because a
  // student can have more than one Google account and each of them is
  // signed in on its own.
  function googleSigninNote(signin) {
    var note = signin || {};
    if (note.status === "running") {
      return "A browser window is open" + (note.step ? ": " + note.step : "") +
        ". Finish the sign-in in that window.";
    }
    if (note.status === "failed") {
      return note.detail || "The sign-in in the browser did not finish.";
    }
    return "";
  }

  // What the SIMS card says about the record.
  //
  // "connected" says the credentials are saved.  It does not say the
  // record can be read -- and SIMS can accept a sign-in and hold no
  // attendance page at all.  So the card says when the record was last
  // read, how many records came back, and what went wrong when it did
  // not.  A green badge is not an answer; this is.
  function simsHint(sims) {
    var parts = [];
    if (sims.account) parts.push(sims.account);
    if (!sims.last_fetched_at) {
      parts.push("the record has not been read yet");
    } else {
      parts.push("last read " + momentOf(sims.last_fetched_at));
      parts.push(sims.facts_read + " records");
      if (sims.last_error) parts.push("last error: " + sims.last_error);
    }
    return parts.join(" · ");
  }

  function connectorCard(name, title, description, formFields, onSubmit, connected, note, extraButton, connectedFields) {
    var card = elFrom("div", "connector" + (connected ? " on" : ""));
    var head = elFrom("div", "connector-head");
    head.appendChild(elFrom("span", "connector-title", escapeHtml(title)));
    var badge = elFrom("span", "connector-badge" + (connected ? " on" : ""),
      connected ? "connected" : "not connected");
    head.appendChild(badge);
    card.appendChild(head);
    card.appendChild(elFrom("div", "connector-desc", escapeHtml(description)));
    if (note) {
      card.appendChild(elFrom("div", "connector-desc", escapeHtml(note)));
    }

    if (connected) {
      if (connectedFields) {
        // A connector that can be signed into again shows the field it
        // needs, so the student can hand the password over without
        // taking the connection apart first.  The fields go into a form
        // box, because the card is narrow and a label beside its box
        // is unreadable there.
        var again2 = elFrom("div", "connector-form");
        connectedFields.forEach(function (item) {
          again2.appendChild(item.label);
          again2.appendChild(item.input);
        });
        card.appendChild(again2);
      }
      var connected2 = elFrom("div", "connector-connected");
      var hint = elFrom("span", null, connected.hint || "Connected");
      connected2.appendChild(hint);
      if (extraButton) {
        // A second way out of the card, for a connector that can be
        // signed into again: the student presses one button and the
        // machine does the sign-in.
        var again = elFrom("button", "mini-btn", extraButton.label);
        again.type = "button";
        again.addEventListener("click", function () {
          extraButton.onClick(hint);
        });
        connected2.appendChild(again);
      }
      var remove = elFrom("button", "mini-btn", "Disconnect");
      remove.type = "button";
      remove.addEventListener("click", function () {
        api("/me/connectors/" + name, { method: "DELETE" })
          .then(function () { return loadAccount(); })
          .then(function () { renderAccountPanel(); });
      });
      connected2.appendChild(remove);
      card.appendChild(connected2);
      return card;
    }

    var form = elFrom("form", "connector-form");
    var message = elFrom("div", "account-message");
    formFields.forEach(function (item) {
      form.appendChild(item.label);
      form.appendChild(item.input);
    });
    form.appendChild(message);
    var row = elFrom("div", "correction-row");
    var save = elFrom("button", "mini-btn primary", "Connect");
    save.type = "submit";
    row.appendChild(save);
    form.appendChild(row);
    card.appendChild(form);

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      message.textContent = "";
      save.disabled = true;
      onSubmit(message).then(function () {
        return loadAccount();
      }).then(function () {
        renderAccountPanel();
      }).catch(function (error) {
        message.textContent = error.message;
        save.disabled = false;
      });
    });
    return card;
  }

  // The link to the student's own phone.
  //
  // The QR code *is* the student's WhatsApp identity on this machine, so
  // it is only ever shown to the signed-in student, and it goes nowhere
  // else.  The picture is polled while it is waiting to be scanned,
  // because the code changes every half minute and a stale one cannot
  // be scanned.
  function whatsappPhoneCard() {
    var card = elFrom("div", "connector");
    var head = elFrom("div", "connector-head");
    head.appendChild(elFrom("span", "connector-title", "Your phone"));
    var badge = elFrom("span", "connector-badge", "not linked");
    head.appendChild(badge);
    card.appendChild(head);
    card.appendChild(elFrom("div", "connector-desc",
      "Link your phone by scanning a code in WhatsApp, and the assistant " +
      "can read the groups you are in. Your phone is only ever read: " +
      "nothing is sent from it."));

    var picture = elFrom("div", "qr");
    var image = document.createElement("img");
    image.className = "qr-image";
    image.alt = "The code that links your phone";
    picture.appendChild(image);
    picture.hidden = true;
    card.appendChild(picture);

    var status = elFrom("div", "connector-desc");
    card.appendChild(status);

    var row = elFrom("div", "correction-row");
    var show = elFrom("button", "mini-btn primary", "Show the code");
    show.type = "button";
    var unlink = elFrom("button", "mini-btn", "Unlink");
    unlink.type = "button";
    unlink.hidden = true;
    row.appendChild(show);
    row.appendChild(unlink);
    card.appendChild(row);

    var timer = null;

    function stopPolling() {
      if (timer) {
        clearInterval(timer);
        timer = null;
      }
    }

    function draw(data) {
      badge.textContent = data.linked ? "linked" : "not linked";
      badge.className = "connector-badge" + (data.linked ? " on" : "");
      status.textContent = data.note || "";
      if (data.qr) {
        image.src = data.qr;
        picture.hidden = false;
      } else if (!data.linked) {
        picture.hidden = true;
      }
      if (data.linked) {
        show.hidden = true;
        unlink.hidden = false;
        // **A linked phone whose bridge is not running keeps asking.**
        // The phone is linked, but the bridge that reads it is not
        // running on this machine yet -- the service was restarted, the
        // machine slept.  The panel keeps polling so that the moment the
        // bridge is started the card says "linked" and the messages are
        // read, instead of sitting on a stale "the bridge is not running".
        if (data.state === "linked") {
          if (!timer) timer = setInterval(refresh, 2500);
        } else {
          stopPolling();
        }
        if (data.messages) {
          status.textContent += " " + data.messages +
            (data.messages === 1 ? " message" : " messages") + " read.";
        }
        if (data.groups && data.groups.length) {
          status.textContent += " From: " + data.groups.join(", ") + ".";
        }
        // Whose phone it is.  The link belongs to an account, and the
        // panel has to say so: a phone that is linked to somebody else
        // is not this student's phone, however connected it looks.
        if (data.mine) {
          status.textContent += " Linked to this account.";
        } else if (data.owner) {
          status.textContent += " This phone is linked to " + data.owner +
            ", not to this account.";
        }
        return;
      }
      show.hidden = false;
      // A button that is shown has to be pressable.  The button is
      // turned off while the request is in flight and it was never
      // turned on again: one press and "Show the code" was dead for the
      // rest of the panel's life.  A student whose network had come
      // back could not ask for a code again without reloading the page,
      // and a card with a dead button looks broken rather than busy.
      show.disabled = false;
      unlink.hidden = true;
      // Keep asking while there is something to wait for: the bridge
      // is starting, a code is waiting to be scanned, or the bridge is
      // being brought back after it died.  It stops only when there is
      // nothing left to wait for -- the bridge is not installed, or it
      // has failed and only the student can fix that.
      if (data.state === "not-installed" || data.state === "error") {
        stopPolling();
      } else if (!timer) {
        timer = setInterval(refresh, 2500);
      }
    }

    function refresh() {
      api("/api/whatsapp/link").then(draw).catch(function () {
        stopPolling();
      });
    }

    show.addEventListener("click", function () {
      show.disabled = true;
      status.textContent = "Starting the bridge...";
      api("/api/whatsapp/link", { method: "POST" })
        .then(draw)
        .catch(function (error) {
          status.textContent = error.message;
          show.disabled = false;
        });
    });

    unlink.addEventListener("click", function () {
      api("/api/whatsapp/link", { method: "DELETE" })
        .then(draw)
        .catch(function (error) { status.textContent = error.message; });
    });

    // The state is asked for straight away, so that a student who
    // comes back to the panel sees that their phone is still linked.
    refresh();
    return card;
  }

  // -- what is stored on this machine -------------------------------------
  //
  // Two different things, and the student may take either of them away:
  //
  //   * the **cached copies** -- the classroom, the calendar, the pages,
  //     the posts, the notices -- which are copies of things that live
  //     somewhere else;
  //   * the **attached accounts** -- the credentials -- which are the
  //     thing that is allowed to fetch those copies again.
  //
  // Emptying a cache removes what is stored.  Detaching an account
  // stops it filling up again.  They are kept apart on purpose.
  function storedSection() {
    var section = elFrom("div", "stored");
    section.appendChild(elFrom("div", "section-head", "What is stored on this machine"));
    var body = elFrom("div", "stored-body");
    body.appendChild(elFrom("div", "record-empty", "Reading\u2026"));
    section.appendChild(body);

    api("/api/pupa/cached").then(function (data) {
      body.innerHTML = "";
      var cached = data.cached || [];
      var attached = data.attached || [];

      if (!cached.length && !attached.length) {
        body.appendChild(elFrom("div", "record-empty",
          "Nothing is stored for this account yet."));
        return;
      }

      if (attached.length) {
        var att = elFrom("div", "stored-group");
        att.appendChild(elFrom("div", "stored-group-head", "Attached accounts"));
        attached.forEach(function (item) {
          var row = elFrom("div", "stored-row");
          var text = elFrom("div", "stored-text");
          text.appendChild(elFrom("strong", null, escapeHtml(item.title)));
          var line = item.account ? escapeHtml(item.account) : "connected";
          text.appendChild(elFrom("div", "stored-when", line));
          row.appendChild(text);
          var drop = elFrom("button", "mini-btn", "Detach");
          drop.type = "button";
          drop.addEventListener("click", function () {
            api("/me/connectors/" + encodeURIComponent(item.name), { method: "DELETE" })
              .then(function () { return loadAccount(); })
              .then(function () { renderAccountPanel(); })
              .catch(function () { /* the service is not answering */ });
          });
          row.appendChild(drop);
          att.appendChild(row);
        });
        body.appendChild(att);
      }

      if (cached.length) {
        var cache = elFrom("div", "stored-group");
        cache.appendChild(elFrom("div", "stored-group-head", "Cached copies"));
        cached.forEach(function (item) {
          var row = elFrom("div", "stored-row");
          var text = elFrom("div", "stored-text");
          text.appendChild(elFrom("strong", null, escapeHtml(item.title)));
          var detail = escapeHtml(item.detail || "");
          if (item.count) {
            detail = detail + " \u00b7 " + item.count +
              (item.count === 1 ? " thing" : " things");
          }
          text.appendChild(elFrom("div", "stored-when", detail));
          row.appendChild(text);
          var drop = elFrom("button", "mini-btn", "Remove");
          drop.type = "button";
          drop.addEventListener("click", function () {
            api("/api/pupa/cached/" + encodeURIComponent(item.key), { method: "DELETE" })
              .then(function () { renderAccountPanel(); })
              .catch(function () { /* the service is not answering */ });
          });
          row.appendChild(drop);
          cache.appendChild(row);
        });
        var clear = elFrom("button", "mini-btn", "Clear the cached copies");
        clear.type = "button";
        clear.addEventListener("click", function () {
          api("/api/pupa/cached", { method: "DELETE" })
            .then(function () { renderAccountPanel(); })
            .catch(function () { /* the service is not answering */ });
        });
        cache.appendChild(clear);
        body.appendChild(cache);
      }
    }).catch(function (error) {
      body.innerHTML = "";
      body.appendChild(notice("warn", error.message));
    });

    return section;
  }

  // The Google card, with a row for every Google account.
  //
  // A student can have more than one: the course Gmail of their own and
  // the Gmail of a group they sit in.  The answer is read from all of
  // them, and each of them is a row here -- the one that is connected,
  // the one that has to be signed in again, and the one to take away.
  function googleAccountsCard(google) {
    var accounts = (google && google.accounts) || [];
    var card = elFrom("div", "connector" + (accounts.length ? " on" : ""));
    var head = elFrom("div", "connector-head");
    head.appendChild(elFrom("span", "connector-title",
      "Google Classroom & Calendar"));
    head.appendChild(elFrom(
      "span",
      "connector-badge" + (accounts.length ? " on" : ""),
      accounts.length
        ? accounts.length + (accounts.length === 1 ? " account" : " accounts")
        : "not connected"
    ));
    card.appendChild(head);
    card.appendChild(elFrom("div", "connector-desc",
      "Your coursework and your calendar, with your own Google accounts. " +
      "Add more than one if you are in more than one classroom -- the " +
      "answer is read from all of them."));

    // One row for each account that is connected.
    accounts.forEach(function (one) {
      card.appendChild(googleAccountRow(one));
    });

    // The form that adds another one.
    var form = elFrom("form", "connector-form");
    var message = elFrom("div", "account-message");
    var address = field("Google address", "googleEmail", "text",
      "the Gmail you use for the classroom");
    var password = field("Google password", "googlePassword", "password",
      "your Google password");
    form.appendChild(address.label);
    form.appendChild(address.input);
    form.appendChild(password.label);
    form.appendChild(password.input);
    form.appendChild(message);
    var row = elFrom("div", "correction-row");
    var save = elFrom("button", "mini-btn primary",
      accounts.length ? "Add another Google account" : "Connect");
    save.type = "submit";
    row.appendChild(save);
    form.appendChild(row);
    card.appendChild(form);

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      message.textContent = "";
      save.disabled = true;
      var email = address.input.value.trim();
      var secret = password.input.value;
      api("/me/connectors/google", {
        method: "PUT", body: { account: email, secret: secret }
      }).then(function (data) {
        password.input.value = "";
        if (data && data.browser) {
          // Google wants a captcha and a captcha needs a person.  A
          // window has opened on the student's own screen; the card
          // watches it and says what it is doing.
          message.textContent = data.detail || "A browser window has opened.";
          watchGoogleSignIn(email);
          return;
        }
        message.textContent = "Connected. The classroom and the calendar of "
          + email + " are yours now.";
        loadAccount();
        renderAccountPanel();
      }).catch(function (error) {
        message.textContent = error.message;
        save.disabled = false;
      });
    });
    return card;
  }

  // One Google account, in one row.
  //
  // The row says which account it is and whether its session is alive,
  // and it carries the two things that can be done to it: sign it in
  // again, and take it away.  The address is in the row because a
  // student with two of them cannot tell which is which otherwise.
  function googleAccountRow(one) {
    var row = elFrom("div", "account-row");
    var who = elFrom("div", "account-who");
    who.appendChild(elFrom("strong", null,
      escapeHtml(one.account || "a Google account")));
    var parts = [];
    if (one.signed_in) {
      parts.push(one.password_kept
        ? "connected, and the session renews itself"
        : "connected");
    } else {
      parts.push("the session has to be made again");
    }
    // A sign-in that is going on, or that failed, is said here too.
    var note = googleSigninNote(one.signin);
    if (note) parts.push(note);
    if (one.connected_at) {
      // The store keeps the moment in its own words: an ISO string and
      // not a number of seconds, so it is read as a date and not as a
      // number of milliseconds.
      var when = new Date(one.connected_at);
      if (!isNaN(when.getTime())) {
        parts.push("added " + when.toLocaleDateString(undefined, {
          day: "2-digit", month: "short", year: "numeric"
        }));
      }
    }
    who.appendChild(elFrom("span", null, escapeHtml(parts.join(" · "))));
    row.appendChild(who);

    var again = elFrom("button", "mini-btn", "Sign in again");
    again.type = "button";
    again.addEventListener("click", function () {
      again.disabled = true;
      api("/me/connectors/google/reconnect?account="
        + encodeURIComponent(one.account || ""), { method: "POST" })
        .then(function (data) {
          again.disabled = false;
          if (data && data.browser) {
            // A window has opened on the student's own screen; the card
            // watches it and says what it is doing.
            watchGoogleSignIn(one.account);
            renderAccountPanel();
            return;
          }
          loadAccount();
          renderAccountPanel();
        })
        .catch(function (error) {
          again.disabled = false;
          row.appendChild(notice("warn", error.message));
        });
    });
    row.appendChild(again);

    var remove = elFrom("button", "mini-btn", "Remove");
    remove.type = "button";
    remove.addEventListener("click", function () {
      remove.disabled = true;
      // Only this account goes.  The others are still connected and
      // their record is read again within the minute.
      api("/me/connectors/google?account="
        + encodeURIComponent(one.account || ""), { method: "DELETE" })
        .then(function () { return loadAccount(); })
        .then(function () { renderAccountPanel(); })
        .catch(function (error) {
          remove.disabled = false;
          row.appendChild(notice("warn", error.message));
        });
    });
    row.appendChild(remove);
    return row;
  }

  function renderAccountPanel() {
    openDrawer("Your account", state.user ? state.user.name : "Account");
    var body = elFrom("div", "account");

    var head = elFrom("div", "account-head");
    var avatar = elFrom("div", "account-avatar big",
      (state.user.name || "?").charAt(0).toUpperCase());
    head.appendChild(avatar);
    var who = elFrom("div", "account-who");
    who.appendChild(elFrom("strong", null, escapeHtml(state.user.name)));
    who.appendChild(elFrom("span", null, escapeHtml(state.user.email)));
    head.appendChild(who);
    var signOut = elFrom("button", "mini-btn", "Sign out");
    signOut.type = "button";
    signOut.addEventListener("click", function () {
      api("/logout", { method: "POST" }).then(function () {
        state.user = null;
        state.connectors = {};
        paintAccount();
        renderSignInPanel();
      });
    });
    head.appendChild(signOut);
    body.appendChild(head);

    // -- the students on this machine --
    //
    // **There is one student on this machine.**  There used to be a
    // list of the students here and a form to add another one, and the
    // machine kept a SIMS record, a Google account and a phone for
    // each of them.  That is gone: a laptop belongs to one student.
    //
    // What a student has more than one of is their **Google account** --
    // the course Gmail of their own and the Gmail of a group they sit
    // in -- and those are under "Your connections" below, one row for
    // each of them, and the record of each is read and the courses are
    // put together afterwards.

    // -- quick links --
    var links = elFrom("div", "quick-links");
    links.appendChild(elFrom("div", "section-head", "Open"));
    var linkRow = elFrom("div", "link-row");
    [["Meet", "meet"], ["Zoom", "zoom"], ["Classroom", "classroom"], ["SIMS", "sms"]]
      .forEach(function (pair) {
        var anchor = document.createElement("a");
        anchor.className = "quick-link";
        anchor.href = state.links[pair[1]] || "#";
        anchor.target = "_blank";
        anchor.rel = "noopener noreferrer";
        anchor.textContent = pair[0];
        linkRow.appendChild(anchor);
      });
    links.appendChild(linkRow);
    body.appendChild(links);

    // -- connectors --
    var connectors = elFrom("div", "connectors");
    connectors.appendChild(elFrom("div", "section-head", "Your connections"));
    var status = state.connectors || {};

    connectors.appendChild(connectorCard(
      "sims", "SIMS", "Your own student record: attendance, results, schedule and fees.",
      [
        field("SIMS username", "simsAccount", "text", "your SIMS username"),
        field("SIMS password", "simsSecret", "password", "your SIMS password")
      ],
      function (message) {
        var account = document.getElementById("simsAccount").value.trim();
        var secret = document.getElementById("simsSecret").value;
        return api("/me/connectors/sims", {
          method: "PUT", body: { account: account, secret: secret }
        });
      },
      status.sims && status.sims.connected
        ? { hint: simsHint(status.sims) }
        : null,
      null,
      // A button that reads the record now, so the student can see
      // whether it can be read without asking a question about it.
      status.sims && status.sims.connected
        ? {
            label: "Test now",
            onClick: function (hint) {
              hint.textContent = "Reading the record\u2026";
              api("/me/connectors/sims/test", { method: "POST" })
                .then(function (data) {
                  hint.textContent = simsHint((data && data.sims) || {});
                })
                .catch(function (error) {
                  hint.textContent = error.message;
                });
            }
          }
        : null
    ));

    // The Google card.
    //
    // **A student can have more than one Google account.**  The course
    // Gmail of their own and the Gmail of a group they sit in are both
    // classrooms worth answering from, and the answer is read from all
    // of them.  So the card is a list: one row for every account that
    // is connected -- each with the two things that can be done to it,
    // sign it in again and take it away -- and a form to add another
    // one.
    connectors.appendChild(googleAccountsCard(status.google));

    connectors.appendChild(connectorCard(
      "zoom", "Zoom", "Your meetings, and the ability to create a new one.",
      [
        field("Personal access token", "zoomToken", "password", "a Zoom access token")
      ],
      function (message) {
        var token = document.getElementById("zoomToken").value;
        return api("/me/connectors/zoom", {
          method: "PUT", body: { secret: token }
        });
      },
      status.zoom && status.zoom.connected
        ? { hint: status.zoom.hint || "connected" }
        : null
    ));

    // **The phone is what connects WhatsApp.**  The card that asks for a
    // Meta business account -- a phone number id and a permanent access
    // token -- is gone: it is a second door to the same place, and the
    // student has one door already, and it is the one their own phone
    // opens.  The card that links that phone stays.
    connectors.appendChild(whatsappPhoneCard());

    connectors.appendChild(connectorCard(
      "website", "University website",
      "Watch the university's pages. Each page is fetched, hashed and kept " +
      "in your profile, and the ones that changed are added to what the " +
      "assistant can quote.",
      [
        textArea("Pages to watch", "siteUrls", "one URL per line",
          (status.website && status.website.urls || []).join("\n"))
      ],
      function (message) {
        var urls = document.getElementById("siteUrls").value
          .split("\n")
          .map(function (line) { return line.trim(); })
          .filter(function (line) { return line.length > 0; });
        return api("/me/connectors/website", {
          method: "PUT", body: { extra: { urls: urls } }
        }).then(function () {
          return api("/personal/refresh", { method: "POST" });
        }).then(function (report) {
          var failed = report.errors || {};
          if (Object.keys(failed).length) {
            message.textContent =
              "Connected, but some of it could not be collected: " +
              Object.keys(failed).map(function (key) { return key + " (" + failed[key] + ")"; }).join(", ");
          } else {
            message.textContent = "Connected. The pages are collected on a schedule.";
          }
        });
      },
      status.website && status.website.connected
        ? { hint: status.website.hint || "connected" }
        : null
    ));

    connectors.appendChild(connectorCard(
      "facebook", "Facebook page",
      "Collect the posts of a Facebook page -- the department's notices, " +
      "exam dates, results. Each post is kept in your profile and added " +
      "to what the assistant can quote.",
      [
        field("Page name or id", "fbPage", "text", "the page's name, id or URL"),
        field("Page access token", "fbToken", "password", "Meta developer console")
      ],
      function (message) {
        var page = document.getElementById("fbPage").value.trim();
        var token = document.getElementById("fbToken").value;
        return api("/me/connectors/facebook", {
          method: "PUT",
          body: { account: page, secret: token, extra: { page: page, access_token: token } }
        }).then(function () {
          return api("/personal/refresh", { method: "POST" });
        }).then(function (report) {
          var failed = report.errors || {};
          if (failed.facebook) {
            message.textContent = "Connected, but the page could not be read: " + failed.facebook;
          } else {
            message.textContent = "Connected. The posts are collected on a schedule.";
          }
        });
      },
      status.facebook && status.facebook.connected
        ? { hint: status.facebook.hint || "connected" }
        : null
    ));

    body.appendChild(connectors);

    // -- what is stored, and what can be taken away --
    body.appendChild(storedSection());

    // -- the record itself --
    var record = elFrom("div", "record");
    record.appendChild(elFrom("div", "section-head", "Your record"));
    var recordBody = elFrom("div", "record-body", "Reading…");
    record.appendChild(recordBody);
    body.appendChild(record);
    el.drawerBody.appendChild(body);

    api("/personal/summary").then(function (summary) {
      recordBody.innerHTML = "";
      var notes = summary.notes || [];
      notes.forEach(function (note) {
        recordBody.appendChild(elFrom("div", "record-note", escapeHtml(note)));
      });

      var sims = summary.sims || {};
      var simsKeys = Object.keys(sims);
      if (!simsKeys.length) {
        recordBody.appendChild(elFrom("div", "record-empty",
          "No SIMS record has been read yet. It is read the first time you " +
          "ask a question about your own attendance, results or schedule."));
      } else {
        simsKeys.forEach(function (key) {
          var group = elFrom("div", "record-group");
          group.appendChild(elFrom("div", "record-group-head", escapeHtml(key)));
          (sims[key] || []).forEach(function (line) {
            group.appendChild(elFrom("div", "record-line", escapeHtml(line)));
          });
          recordBody.appendChild(group);
        });
      }

      (summary.classroom || []).forEach(function (course) {
        var group = elFrom("div", "record-group");
        group.appendChild(elFrom("div", "record-group-head",
          escapeHtml(course.name + (course.section ? " · " + course.section : ""))));
        (course.assignments || []).forEach(function (work) {
          group.appendChild(elFrom("div", "record-line",
            escapeHtml(work.title + " — due " + (work.due || "no date"))));
        });
        recordBody.appendChild(group);
      });

      // The collected pages and posts.  These are the university side of
      // the record -- what was collected, and when.
      if ((summary.website || []).length) {
        var siteGroup = elFrom("div", "record-group");
        siteGroup.appendChild(elFrom("div", "record-group-head",
          escapeHtml("Website — " + summary.website.length + " page" +
            (summary.website.length === 1 ? "" : "s") + " collected")));
        summary.website.forEach(function (page) {
          siteGroup.appendChild(elFrom("div", "record-line",
            escapeHtml((page.title || page.url) +
              (page.error ? " — " + page.error : ""))));
        });
        recordBody.appendChild(siteGroup);
      }

      if ((summary.facebook || []).length) {
        var fbGroup = elFrom("div", "record-group");
        fbGroup.appendChild(elFrom("div", "record-group-head",
          escapeHtml("Facebook — " + (summary.facebook_page || "page") + " · " +
            summary.facebook.length + " post" +
            (summary.facebook.length === 1 ? "" : "s"))));
        summary.facebook.forEach(function (post) {
          var line = (post.created_time ? post.created_time + " — " : "") +
            (post.message || "").split("\n")[0];
          fbGroup.appendChild(elFrom("div", "record-line", escapeHtml(line)));
        });
        recordBody.appendChild(fbGroup);
      }

      (summary.calendar || []).forEach(function (event) {
        var group = elFrom("div", "record-group");
        group.appendChild(elFrom("div", "record-group-head",
          escapeHtml(event.title)));
        group.appendChild(elFrom("div", "record-line",
          escapeHtml(event.start + (event.meet_link ? " · " + event.meet_link : ""))));
        recordBody.appendChild(group);
      });

      (summary.zoom || []).forEach(function (meeting) {
        var group = elFrom("div", "record-group");
        group.appendChild(elFrom("div", "record-group-head", escapeHtml(meeting.topic)));
        group.appendChild(elFrom("div", "record-line", escapeHtml(meeting.join_url)));
        recordBody.appendChild(group);
      });
    }).catch(function (error) {
      recordBody.innerHTML = "";
      recordBody.appendChild(notice("warn", error.message));
    });
  }

  // ── the voice ────────────────────────────────────────────
  // Two things, and they are separate on purpose:
  //
  //   * the microphone, which takes the question the student speaks;
  //   * the speaker, which reads the answer back.
  //
  // Both are optional.  A browser without the Web Speech API still has
  // a perfectly good text box, so a missing capability hides its
  // button rather than showing a dead one.
  //
  // The machine's own voice is preferred when it is there: it is
  // Windows' speech synthesiser, it is free, and it is genuinely
  // offline.  Chrome may fetch a voice from the cloud, so the browser's
  // voice is the fallback rather than the promise.
  //
  // The choices are remembered, because a student who speaks Bangla
  // once should not have to say so every time.

  var voice = {
    recognition: null,   // the SpeechRecognition object
    listening: false,
    lang: "en-US",       // what the microphone listens for
    speak: false,        // whether the answers are read out
    local: false,        // the machine's own voice is there
    audio: null          // the <audio> that plays the local voice
  };

  function voiceStore(key, value) {
    try {
      if (value === undefined) return localStorage.getItem(key);
      localStorage.setItem(key, value);
      return value;
    } catch (e) {
      return value;
    }
  }

  function isBanglaText(text) {
    return /[\u0980-\u09FF]/.test(text || "");
  }

  function renderLang() {
    var bangla = voice.lang === "bn-BD";
    el.langBtn.textContent = bangla ? "বাং" : "EN";
    el.langBtn.title = "The microphone listens for " +
      (bangla ? "Bangla" : "English") + ". Click to change it.";
  }

  function renderSpeak() {
    el.speakBtn.classList.toggle("on", voice.speak);
    el.speakBtn.setAttribute("aria-pressed", voice.speak ? "true" : "false");
    el.speakBtn.title = voice.speak
      ? "The answers are read out. Click to stop reading them."
      : "Read the answers out loud";
  }

  function stopListening() {
    voice.listening = false;
    el.micBtn.classList.remove("listening");
  }

  function startListening() {
    if (!voice.recognition || voice.listening) return;
    try {
      voice.recognition.lang = voice.lang;
      voice.recognition.start();
      voice.listening = true;
      el.micBtn.classList.add("listening");
    } catch (e) {
      stopListening();
    }
  }

  function speakWithBrowser(text) {
    if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) return;
    try {
      window.speechSynthesis.cancel();
      var utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = isBanglaText(text) ? "bn-BD" : "en-US";
      var list = window.speechSynthesis.getVoices() || [];
      for (var i = 0; i < list.length; i++) {
        if (list[i].lang &&
            list[i].lang.toLowerCase().indexOf(utterance.lang.slice(0, 2)) === 0) {
          utterance.voice = list[i];
          break;
        }
      }
      utterance.onend = function () { el.speakBtn.classList.remove("speaking"); };
      utterance.onerror = function () { el.speakBtn.classList.remove("speaking"); };
      window.speechSynthesis.speak(utterance);
      el.speakBtn.classList.add("speaking");
    } catch (e) {
      el.speakBtn.classList.remove("speaking");
    }
  }

  function speakWithLocalVoice(text) {
    fetch("/api/voice/speak", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: text })
    }).then(function (response) {
      if (!response.ok) throw new Error("the local voice said no");
      return response.blob();
    }).then(function (blob) {
      if (!voice.audio) {
        voice.audio = new Audio();
        voice.audio.addEventListener("ended", function () {
          el.speakBtn.classList.remove("speaking");
        });
      }
      if (voice.audio.src) URL.revokeObjectURL(voice.audio.src);
      voice.audio.src = URL.createObjectURL(blob);
      el.speakBtn.classList.add("speaking");
      return voice.audio.play();
    }).catch(function () {
      // The machine's voice could not do it -- the browser's can.
      speakWithBrowser(text);
    });
  }

  function stopSpeaking() {
    if (voice.audio) {
      try { voice.audio.pause(); } catch (e) { /* nothing to pause */ }
    }
    if (window.speechSynthesis) {
      try { window.speechSynthesis.cancel(); } catch (e) { /* nothing to cancel */ }
    }
    el.speakBtn.classList.remove("speaking");
  }

  function speakAnswer(text) {
    if (!text) return;
    stopSpeaking();
    // The local voice is an English voice on most machines, so a Bangla
    // answer goes to the browser, which may have a Bangla voice and
    // which can at least try.
    if (voice.local && !isBanglaText(text)) {
      speakWithLocalVoice(text);
      return;
    }
    speakWithBrowser(text);
  }

  function initVoice() {
    var Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    voice.lang = voiceStore("campuspu.voice.lang") || "en-US";
    voice.speak = voiceStore("campuspu.voice.speak") === "on";

    if (Recognition) {
      try {
        voice.recognition = new Recognition();
        voice.recognition.continuous = false;
        voice.recognition.interimResults = false;
        voice.recognition.lang = voice.lang;
        voice.recognition.onresult = function (event) {
          var transcript = "";
          for (var i = 0; i < event.results.length; i++) {
            transcript += event.results[i][0].transcript;
          }
          stopListening();
          if (!transcript.trim()) return;
          // The transcript goes into the box and not straight into the
          // conversation.  A misheard word is easy to correct there and
          // awkward to unpick out of the history afterwards.
          el.input.value = transcript.trim();
          autoSize();
          el.input.focus();
        };
        voice.recognition.onerror = function () { stopListening(); };
        voice.recognition.onend = function () { stopListening(); };
        el.micBtn.hidden = false;
        el.langBtn.hidden = false;
        renderLang();
      } catch (e) {
        voice.recognition = null;
      }
    }

    // The speaker.  The browser's voice is there straight away; the
    // machine's own voice is preferred once the service has said that
    // it has one.
    if (window.speechSynthesis) {
      el.speakBtn.hidden = false;
      renderSpeak();
    }
    api("/api/voice").then(function (cap) {
      voice.local = !!(cap && cap.available);
      if (voice.local) {
        el.speakBtn.hidden = false;
        renderSpeak();
      }
    }).catch(function () {
      // No local voice on this machine; the browser's one is still there.
    });
  }

  // ── stopping an answer ───────────────────────────────────
  //
  // A long answer is not a thing you have to sit through.  While the
  // assistant is writing, the send button becomes Stop: pressing it
  // ends the stream and keeps whatever has arrived, so a student who
  // has read enough can say so without losing the answer.
  function updateComposerAction() {
    if (!el.send) return;
    var running = !!state.busy;
    var hasDraft = !!(el.input && el.input.value.trim());
    var canStop = running && !!state.abort;
    var queueing = running && hasDraft;
    var stopping = canStop && !hasDraft;
    el.send.classList.toggle("is-queue", queueing);
    el.send.classList.toggle("is-stop", stopping);
    var labelText = queueing ? "Queue" : (stopping ? "Stop" : "Send");
    var actionName = queueing ? "Queue after current answer" :
      (stopping ? "Stop generating" : "Send");
    el.send.setAttribute("aria-label", actionName);
    el.send.title = actionName;
    var label = el.send.querySelector(".send-label");
    if (label) label.textContent = labelText;
    el.send.disabled = running ? (!hasDraft && !canStop) : !hasDraft;
  }

  function setStopping() {
    updateComposerAction();
  }

  function stopAnswer() {
    if (!state.abort) return;
    try { state.abort.abort(); } catch (e) { /* the stream is already over */ }
    state.abort = null;
    state.abortSession = "";
  }

  // ── wiring ───────────────────────────────────────────────
  function autoSize() {
    el.input.style.height = "auto";
    el.input.style.height = Math.min(el.input.scrollHeight, 180) + "px";
    updateComposerAction();
  }

  el.input.addEventListener("input", function () {
    autoSize();
    liveWatch();
  });

  el.input.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      el.composer.dispatchEvent(new Event("submit", { cancelable: true }));
    }
  });

  if (el.jump) {
    el.jump.addEventListener("click", function () {
      el.thread.scrollTo({ top: el.thread.scrollHeight, behavior: "smooth" });
      hideJumpPill();
    });
  }

  el.send.addEventListener("click", function () {
    // One control sends now, queues a draft behind an active turn, or
    // stops the active answer when the composer is empty.
    var question = el.input.value.trim();
    if (state.busy && !question) { stopAnswer(); return; }
    if (!question) return;
    send(question, false);
  });

  el.composer.addEventListener("submit", function (event) {
    event.preventDefault();
    var question = el.input.value.trim();
    if (!question) return;
    // send() queues a non-empty draft when another turn is active.
    // The same Enter key and Send control work in either state.
    send(question, false);
  });

  // ── the voice, wired ─────────────────────────────────────

  el.micBtn.addEventListener("click", function () {
    if (voice.listening) {
      // Stopping the recognition is what ends the listening; the
      // onend handler takes the button back to its quiet state.
      if (voice.recognition) {
        try { voice.recognition.stop(); } catch (e) { stopListening(); }
      }
      stopListening();
      return;
    }
    startListening();
  });

  el.langBtn.addEventListener("click", function () {
    voice.lang = voice.lang === "bn-BD" ? "en-US" : "bn-BD";
    voiceStore("campuspu.voice.lang", voice.lang);
    if (voice.recognition) voice.recognition.lang = voice.lang;
    renderLang();
  });

  el.speakBtn.addEventListener("click", function () {
    voice.speak = !voice.speak;
    voiceStore("campuspu.voice.speak", voice.speak ? "on" : "off");
    renderSpeak();
    if (!voice.speak) {
      stopSpeaking();
      return;
    }
    // Turning it on says the last answer out loud straight away, so
    // the student hears what they turned it on for.
    if (state.lastSpeech) speakAnswer(state.lastSpeech);
  });

  el.suggestions.addEventListener("click", function (event) {
    var button = event.target.closest(".suggestion");
    if (!button) return;
    el.input.value = button.getAttribute("data-q") || "";
    autoSize();
    send(button.getAttribute("data-q"), false);
  });

  // The gate form: the same sign-in the panel offers, put where a new
  // student meets it.
  if (el.gateForm) {
    el.gateForm.addEventListener("submit", function (event) {
      event.preventDefault();
      var message = document.getElementById("gateMessage");
      var email = document.getElementById("gateEmail");
      var password = document.getElementById("gatePassword");
      var button = document.getElementById("gateSignIn");
      message.textContent = "";
      button.disabled = true;
      api("/login", {
        method: "POST",
        body: { email: email.value.trim(), password: password.value }
      }).then(function (data) {
        state.user = data.user;
        paintAccount();
        password.value = "";
      }).catch(function (error) {
        message.textContent = error.message;
        button.disabled = false;
      });
    });
    var toSignUp = document.getElementById("gateSignUp");
    if (toSignUp) toSignUp.addEventListener("click", openAccountPanel);
  }

  el.newChat.addEventListener("click", newChat);

  el.teachBtn.addEventListener("click", function () {
    loadKnowledge();
    el.drawer.classList.add("open");
    el.scrim.classList.add("on");
  });

  el.teachItBtn.addEventListener("click", openTeachPanel);

  el.accountBtn.addEventListener("click", openAccountPanel);
  if (el.pupaBtn) el.pupaBtn.addEventListener("click", openPupaPanel);
  el.sidebarAccount.addEventListener("click", openAccountPanel);

  el.drawerClose.addEventListener("click", closeDrawer);
  el.scrim.addEventListener("click", closeDrawer);
  // Hovering a citation number previews the passage behind it, so the
  // evidence is one glance away and the drawer is only needed to read more.
  // Only the newest answer is previewed: state.sources belongs to it, and a
  // preview for an older answer would show the wrong passage.
  var citePop = elFrom("div", "cite-pop");
  citePop.hidden = true;
  document.body.appendChild(citePop);
  function hideCitePop() { citePop.hidden = true; }
  el.thread.addEventListener("mouseover", function (event) {
    var chip = event.target.closest ? event.target.closest(".cite") : null;
    if (!chip) return;
    var bots = el.thread.querySelectorAll(".msg-bot");
    if (!bots.length || !bots[bots.length - 1].contains(chip)) return;
    var src = sourceByLabel(chip.getAttribute("data-src"));
    if (!src) return;
    var snippet = (src.snippet || "").replace(/\s+/g, " ").trim();
    if (snippet.length > 220) snippet = snippet.slice(0, 217) + "\u2026";
    citePop.innerHTML =
      "<strong>" + escapeHtml(src.document || "Untitled") + "</strong>" +
      "<span>" + escapeHtml(snippet) + "</span>";
    citePop.hidden = false;
    var rect = chip.getBoundingClientRect();
    var width = Math.min(320, window.innerWidth - 24);
    citePop.style.width = width + "px";
    citePop.style.left = Math.max(12, Math.min(rect.left, window.innerWidth - width - 12)) + "px";
    var top = rect.bottom + 8;
    citePop.style.top = top + "px";
    if (top + citePop.offsetHeight > window.innerHeight - 12) {
      citePop.style.top = Math.max(12, rect.top - citePop.offsetHeight - 8) + "px";
    }
  });
  el.thread.addEventListener("mouseout", function (event) {
    if (event.target.closest && event.target.closest(".cite")) hideCitePop();
  });
  el.thread.addEventListener("scroll", hideCitePop);

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") { closeDrawer(); el.sidebar.classList.remove("open"); }
  });

  el.thread.addEventListener("click", function (event) {
    var cite = event.target.closest(".cite");
    if (cite) { openSource(cite.getAttribute("data-src")); }
  });

  // **The menu button is the sidebar's toggle on every screen.**  On a
  // wide screen it collapses the sidebar (the chat gets the whole width);
  // on a narrow screen it opens the sidebar as a drawer over the chat.
  // The choice on a wide screen is remembered, because a shelf that
  // opens itself every time the page is loaded is a shelf the student
  // did not get to choose.
  var narrow = window.matchMedia("(max-width: 860px)");
  function sidebarCollapsed() {
    return el.app.classList.contains("sidebar-collapsed");
  }
  function rememberCollapse(collapsed) {
    try { window.localStorage.setItem("campus-pu-sidebar", collapsed ? "closed" : "open"); } catch (error) { /* private mode */ }
  }
  function restoreCollapse() {
    var saved = "";
    try { saved = window.localStorage.getItem("campus-pu-sidebar") || ""; } catch (error) { saved = ""; }
    el.app.classList.toggle("sidebar-collapsed", saved === "closed");
  }
  restoreCollapse();
  el.menuBtn.addEventListener("click", function () {
    if (narrow.matches) {
      el.sidebar.classList.add("open");
      el.scrim.classList.add("on");
      return;
    }
    var collapsed = !sidebarCollapsed();
    el.app.classList.toggle("sidebar-collapsed", collapsed);
    rememberCollapse(collapsed);
  });
  el.sidebarClose.addEventListener("click", function () {
    el.sidebar.classList.remove("open");
    el.scrim.classList.remove("on");
  });

  // The access gate.
  //
  // A service that is reachable from another machine is behind a
  // password.  The page asks for it before it does anything else: a
  // page that tried every endpoint and failed would look broken rather
  // than locked, and the student would be sent looking for a fault that
  // is not there.
  //
  // The password is asked for once.  The service answers with a cookie
  // that says this browser has been let in, so it is typed once rather
  // than once per question.
  function checkTheAccess() {
    return fetch("/access", { headers: { Accept: "application/json" } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        state.accessNeeded = !!(data && data.needed);
        return state.accessNeeded;
      })
      .catch(function () {
        // The service is not answering at all, which is a different
        // thing and is said where it is said.
        return false;
      });
  }

  function showTheAccessGate(message) {
    if (el.accessGate) el.accessGate.hidden = false;
    if (el.welcome) el.welcome.hidden = true;
    if (el.composerWrap) el.composerWrap.hidden = true;
    if (el.palette) el.palette.hidden = true;
    if (el.gate) el.gate.hidden = true;
    var box = document.getElementById("accessMessage");
    if (box) box.textContent = message || "";
    var field = document.getElementById("accessPassword");
    if (field) {
      field.value = "";
      field.focus();
    }
  }

  if (el.accessForm) {
    el.accessForm.addEventListener("submit", function (event) {
      event.preventDefault();
      var field = document.getElementById("accessPassword");
      var box = document.getElementById("accessMessage");
      var given = field ? field.value : "";
      if (!given) {
        if (box) box.textContent = "The password is needed.";
        return;
      }
      fetch("/access", {
        method: "POST",
        headers: { "X-Campus-PU-Password": given }
      }).then(function (r) {
        if (r.status === 204) {
          // The service has given this browser a cookie that says it
          // has been let in, so the page starts again with everything
          // working.
          window.location.reload();
          return;
        }
        showTheAccessGate("That is not the password for this service.");
      }).catch(function () {
        showTheAccessGate("CAMPUS.PU is not answering. Try once more in a moment.");
      });
    });
  }

  // The page asks whether the service is behind a password before
  // it does anything else, and everything else waits for the answer.
  checkTheAccess().then(function (locked) {
    if (locked) {
      showTheAccessGate();
      return;
    }
    startTheRest();
  });

  function startTheRest() {
    initTheme();
    initVoice();
    state.sessionId = uid();
    renderHistory();
    loadCorpusStatus();
    // And which copy of CAMPUS.PU this is.  The page is the same in every
    // copy, so a student with more than one on the machine needs to be
    // told -- and the sign-in is made to the copy that says so.
    showWhereTheServiceIs();
    // The commands come from the server, so the page and the server can
    // never disagree about what PUPA can do.
    loadCommands();
    // And so does the list of what she can answer.
    loadCapabilities();
    pupa.init();
    // She reminds what she can answer while there is nothing else to
    // read, and she stops once the conversation has started.
    startReminders();
    watchForNotices();
    // The row of chips is the student's, not the page's: it is built from
    // their own record, and it is asked for again after every answer.
    loadSuggestions();
    // The row is one line that slides sideways, and the wheel is the
    // way a student slides it.
    if (el.paletteChips) {
      el.paletteChips.addEventListener("scroll", markTheEdges);
      el.paletteChips.addEventListener(
        "wheel",
        function (event) {
          if (!event.deltaY) return;
          var row = el.paletteChips;
          var before = row.scrollLeft;
          row.scrollLeft += event.deltaY;
          // The page only scrolls away when the row cannot slide any
          // further, which is what a student expects of a row.
          if (row.scrollLeft !== before) event.preventDefault();
        },
        { passive: false }
      );
    }
    // The account decides where the chat list comes from, so it is
    // fetched first and the list is read once the answer is known.
    loadAccount();
    // The quick links are public addresses, but they are only useful once
    // somebody is signed in, so they are fetched with the account.
    api("/personal/links").then(function (links) {
      state.links = links;
    }).catch(function () { /* signed out; the panel asks for a sign-in */ });
    autoSize();
    // The composer is only there for somebody signed in, so the focus
    // goes to the sign-in box until then.
    if (state.user) {
      el.input.focus();
    } else {
      var gateEmail = document.getElementById("gateEmail");
      if (gateEmail) gateEmail.focus();
    }
  }
})();

/* The date and time in the top bar. */
(function () {
  var clock = document.getElementById("clock");
  if (!clock) return;
  function tick() {
    clock.textContent = new Date().toLocaleString("en-GB", {
      weekday: "short", day: "numeric", month: "short", year: "numeric",
      hour: "numeric", minute: "2-digit", hour12: true
    });
  }
  tick();
  setInterval(tick, 1000);
})();
