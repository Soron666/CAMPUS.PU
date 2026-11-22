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
    conversations: [],      // {id, title, at}
    sources: [],            // sources of the turn being rendered
    weak: {},               // label -> true, when the citation is weak
    supplied: {},           // label -> true, when the source is not official
    personal: {},           // label -> true, when the source is the student's own record
    modeLabel: "",          // which backend is answering
    modeKind: "",
    user: null,             // the signed-in account, or null
    connectors: {},         // connector name -> {connected, ...}
    links: {},              // Meet, Zoom, Classroom, SIMS
    personalNotes: []       // connection notes from the last turn
  };

  // ── elements ─────────────────────────────────────────────
  var el = {
    thread: document.getElementById("thread"),
    welcome: document.getElementById("welcome"),
    suggestions: document.getElementById("suggestions"),
    composer: document.getElementById("composer"),
    input: document.getElementById("input"),
    send: document.getElementById("send"),
    newChat: document.getElementById("newChat"),
    history: document.getElementById("history"),
    corpusStat: document.getElementById("corpusStat"),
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
    personalChips: document.getElementById("personalChips")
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

  function elFrom(tag, cls, html) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (html != null) node.innerHTML = html;
    return node;
  }

  function scrollToEnd() {
    el.thread.scrollTop = el.thread.scrollHeight;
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
    src = src.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, function (m, label, href) {
      return keep('<a href="' + href + '" target="_blank" rel="noopener noreferrer">' + label + "</a>");
    });

    var lines = src.split("\n");
    var out = [];
    var list = null;
    var para = [];

    function flushPara() {
      if (para.length) { out.push("<p>" + para.join(" ") + "</p>"); para = []; }
    }
    function closeList() {
      if (list) { out.push("</" + list + ">"); list = null; }
    }
    function appendToItem(html) {
      for (var i = out.length - 1; i >= 0; i--) {
        if (out[i].slice(-5) === "</li>") {
          out[i] = out[i].slice(0, -5) + " " + html + "</li>";
          return;
        }
      }
      para.push(html);
    }

    for (var i = 0; i < lines.length; i++) {
      var t = lines[i].trim();

      if (!t) { flushPara(); closeList(); continue; }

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
  }

  function closeDrawer() {
    el.drawer.classList.remove("open");
    el.scrim.classList.remove("on");
  }

  // ── messages ─────────────────────────────────────────────
  function addUserMessage(text) {
    var wrap = elFrom("div", "msg msg-user");
    wrap.appendChild(elFrom("div", "bubble", escapeHtml(text)));
    el.thread.appendChild(wrap);
    scrollToEnd();
  }

  function addBotMessage() {
    var wrap = elFrom("div", "msg msg-bot");
    var head = elFrom("div", "bot-head");
    head.appendChild(elFrom("div", "bot-mark", "C"));
    head.appendChild(elFrom("div", "bot-name", "CAMPUS.PU"));
    var tag = elFrom("div", "bot-tag", "reading the corpus");
    head.appendChild(tag);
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
      }).catch(function (error) {
        note.textContent = "It could not be saved: " +
          (error && error.message ? error.message : error);
        note.className = "correction-note error";
        save.disabled = false;
        save.textContent = "Save correction";
      });
    });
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

  function send(question, replace) {
    if (state.busy) return;
    question = (question || "").trim();
    if (!question) return;

    // The composer is cleared here, not by whoever called send(), so
    // that every route clears it -- the Enter key, the send button and
    // the suggested questions alike.  A question that stays in the box
    // after it has been asked looks like it has not been sent.
    el.input.value = "";
    autoSize();

    state.personalNotes = [];
    state.busy = true;
    el.send.disabled = true;
    showStatus("thinking…");

    if (el.welcome && el.welcome.parentNode) el.welcome.parentNode.removeChild(el.welcome);
    if (!replace) addUserMessage(question);

    var bot = addBotMessage();
    var body = bot.body;

    var rendered = "";
    var pending = false;
    function paint() {
      pending = false;
      body.innerHTML = renderAnswer(rendered) + '<span class="caret"></span>';
      scrollToEnd();
    }
    function schedule() {
      if (pending) return;
      pending = true;
      requestAnimationFrame(paint);
    }

    fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question: question,
        session_id: state.sessionId,
        replace: !!replace
      })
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
        } else if (event.name === "delta") {
          rendered += data.text || "";
          schedule();
        } else if (event.name === "done") {
          finish(data.answer || {});
        }
      }

      return pump();
    }).catch(function (error) {
      // The service is not answering.  Say what to do about it, because
      // "Failed to fetch" tells the student nothing they can act on.
      body.innerHTML =
        '<div class="notice notice-warn">' +
        '<span class="notice-label">The service is not running</span>' +
        "CAMPUS.PU could not be reached, so there was no answer to give.<br>" +
        "Start it with <code>run_campus_pu.bat</code> and try again." +
        "</div>";
      var again = elFrom("button", "mini-btn", "Try again");
      again.addEventListener("click", function () {
        body.parentNode.removeChild(body.parentNode);
        send(question, replace);
      });
      body.appendChild(again);
      bot.tag.textContent = "not running";
    }).then(function () {
      state.busy = false;
      el.send.disabled = !el.input.value.trim();
      restoreMode();
    });

    function finish(answer) {
      state.weak = {};
      var citations = answer.citations || {};
      (citations.citations || []).forEach(function (c) {
        if (typeof c.support === "number" && c.support < 0.35) state.weak[c.label] = true;
      });

      var text = answer.answer || "";
      body.innerHTML = renderAnswer(text);

      if (answer.refused) {
        body.appendChild(elFrom("div", "notice notice-refusal",
          '<span class="notice-label">Refused</span>' +
          escapeHtml(answer.refusal_reason || "The corpus does not cover this.")));
      } else if (citations.total) {
        var summary = citations.supported + "/" + citations.total +
          " citations point at a passage that supports the sentence (" +
          Math.round((citations.accuracy || 0) * 100) + "%)";
        body.appendChild(elFrom("div", "cite-summary", escapeHtml(summary)));
      }

      renderSources(body, state.sources, false);

      // The connection notes.  These are not warnings about the answer;
      // they are why the answer might be thinner than it should be --
      // "SIMS is not connected", "Google Classroom is not connected".
      var notes = answer.personal_notes || state.personalNotes || [];
      if (notes.length) {
        body.appendChild(elFrom("div", "notice notice-info",
          '<span class="notice-label">Your connections</span>' +
          notes.map(escapeHtml).join("<br>")));
      }

      var warnings = answer.warnings || [];
      if (warnings.length) {
        var w = elFrom("div", "notice notice-warn",
          '<span class="notice-label">Check the sources</span>' +
          warnings.map(escapeHtml).join("<br>"));
        body.appendChild(w);
      }

      bot.tag.textContent = answer.refused
        ? "not in the corpus"
        : answer.personal ? "answered from your record" : "answered";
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

      touchConversation(question);
      scrollToEnd();
    }
  }

  // ── conversations in the sidebar ─────────────────────────
  function loadConversations() {
    try {
      state.conversations = JSON.parse(localStorage.getItem("campuspu.conversations") || "[]");
    } catch (e) {
      state.conversations = [];
    }
  }

  function saveConversations() {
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
    renderHistory();
  }

  function renderHistory() {
    el.history.innerHTML = "";
    if (!state.conversations.length) {
      el.history.appendChild(elFrom("div", "history-empty",
        "Your conversations will appear here."));
      return;
    }
    state.conversations.forEach(function (item) {
      var button = elFrom("button", "history-item" +
        (item.id === state.sessionId ? " active" : ""), escapeHtml(item.title));
      button.type = "button";
      button.addEventListener("click", function () { openConversation(item.id); });
      el.history.appendChild(button);
    });
  }

  function openConversation(id) {
    state.sessionId = id;
    el.thread.innerHTML = "";
    state.sources = [];
    fetch("/chat/history?session_id=" + encodeURIComponent(id))
      .then(function (r) { return r.json(); })
      .then(function (data) {
        (data.turns || []).forEach(function (turn) {
          addUserMessage(turn.question);
          var bot = addBotMessage();
          bot.body.innerHTML = renderAnswer(turn.answer || "");
          bot.tag.textContent = turn.refused ? "not in the corpus" : "answered";
          if (turn.sources && turn.sources.length) {
            state.sources = turn.sources;
            renderSources(bot.body, turn.sources, false);
          }
        });
        renderHistory();
        scrollToEnd();
      })
      .catch(function () { /* the conversation is simply not there any more */ });
    el.sidebar.classList.remove("open");
    el.scrim.classList.remove("on");
  }

  function newChat() {
    state.sessionId = uid();
    state.sources = [];
    state.weak = {};
    el.thread.innerHTML = "";
    el.thread.appendChild(el.welcome);
    el.welcome.hidden = false;
    renderHistory();
    el.input.focus();
  }

  // ── corpus status ────────────────────────────────────────
  function loadCorpusStatus() {
    fetch("/health").then(function (r) { return r.json(); }).then(function (data) {
      var corpus = data.corpus || {};
      if (data.indexed) {
        el.corpusStat.textContent = corpus.documents + " documents · " + corpus.chunks + " passages indexed";
      } else {
        el.corpusStat.textContent = "the corpus has not been indexed yet";
      }

      // The fallback can only quote the corpus.  It cannot hallucinate,
      // which is a good property, but it is not the same product as a
      // model that can read the passages and answer, and the student
      // should be able to see which one is running.
      if (data.provider === "extractive") {
        state.modeLabel = "fallback mode — no local model is running";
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
      return response.json().then(function (data) {
        if (!response.ok) {
          var detail = data && data.detail ? data.detail : "something went wrong";
          throw new Error(detail);
        }
        return data;
      });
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
      return data;
    }).catch(function () {
      state.user = null;
      paintAccount();
    });
  }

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
    renderPersonalChips();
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

  function connectorCard(name, title, description, formFields, onSubmit, connected) {
    var card = elFrom("div", "connector" + (connected ? " on" : ""));
    var head = elFrom("div", "connector-head");
    head.appendChild(elFrom("span", "connector-title", escapeHtml(title)));
    var badge = elFrom("span", "connector-badge" + (connected ? " on" : ""),
      connected ? "connected" : "not connected");
    head.appendChild(badge);
    card.appendChild(head);
    card.appendChild(elFrom("div", "connector-desc", escapeHtml(description)));

    if (connected) {
      var connected2 = elFrom("div", "connector-connected");
      connected2.appendChild(elFrom("span", null, connected.hint || "Connected"));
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
        ? { hint: status.sims.account + (status.sims.hint ? " · " + status.sims.hint : "") }
        : null
    ));

    connectors.appendChild(connectorCard(
      "google", "Google Classroom & Calendar",
      "Your coursework and your calendar, with your own Google account.",
      [
        field("Client id", "googleClientId", "text", "from Google Cloud console"),
        field("Client secret", "googleClientSecret", "password", "from Google Cloud console")
      ],
      function (message) {
        var clientId = document.getElementById("googleClientId").value.trim();
        var clientSecret = document.getElementById("googleClientSecret").value;
        return api("/me/connectors/google", {
          method: "PUT",
          body: { extra: { client_id: clientId, client_secret: clientSecret } }
        }).then(function () {
          return api("/me/google/authorise");
        }).then(function (data) {
          window.open(data.url, "_blank", "noopener");
          message.textContent = "Your browser should have opened Google's consent " +
            "screen. Sign in there and the connection is made.";
        });
      },
      status.google && status.google.connected
        ? { hint: "signed in with Google" }
        : null
    ));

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

    connectors.appendChild(connectorCard(
      "whatsapp", "WhatsApp", "Share an answer into a group, and read the groups you are in.",
      [
        field("Phone number id", "waNumberId", "text", "Meta business account"),
        field("Permanent access token", "waToken", "password", "Meta business account")
      ],
      function (message) {
        var numberId = document.getElementById("waNumberId").value.trim();
        var token = document.getElementById("waToken").value;
        return api("/me/connectors/whatsapp", {
          method: "PUT",
          body: { extra: { phone_number_id: numberId, access_token: token } }
        });
      },
      status.whatsapp && status.whatsapp.connected
        ? { hint: "connected" }
        : null
    ));

    body.appendChild(connectors);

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

  // ── wiring ───────────────────────────────────────────────
  function autoSize() {
    el.input.style.height = "auto";
    el.input.style.height = Math.min(el.input.scrollHeight, 180) + "px";
    el.send.disabled = state.busy || !el.input.value.trim();
  }

  el.input.addEventListener("input", autoSize);

  el.input.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      el.composer.dispatchEvent(new Event("submit", { cancelable: true }));
    }
  });

  el.composer.addEventListener("submit", function (event) {
    event.preventDefault();
    var question = el.input.value.trim();
    if (!question) return;
    el.input.value = "";
    autoSize();
    send(question, false);
  });

  el.suggestions.addEventListener("click", function (event) {
    var button = event.target.closest(".suggestion");
    if (!button) return;
    el.input.value = button.getAttribute("data-q") || "";
    autoSize();
    send(button.getAttribute("data-q"), false);
  });

  el.newChat.addEventListener("click", newChat);

  el.teachBtn.addEventListener("click", function () {
    loadKnowledge();
    el.drawer.classList.add("open");
    el.scrim.classList.add("on");
  });

  el.teachItBtn.addEventListener("click", openTeachPanel);

  el.accountBtn.addEventListener("click", openAccountPanel);
  el.sidebarAccount.addEventListener("click", openAccountPanel);

  el.drawerClose.addEventListener("click", closeDrawer);
  el.scrim.addEventListener("click", closeDrawer);
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") { closeDrawer(); el.sidebar.classList.remove("open"); }
  });

  el.thread.addEventListener("click", function (event) {
    var cite = event.target.closest(".cite");
    if (cite) { openSource(cite.getAttribute("data-src")); }
  });

  el.menuBtn.addEventListener("click", function () {
    el.sidebar.classList.add("open");
    el.scrim.classList.add("on");
  });
  el.sidebarClose.addEventListener("click", function () {
    el.sidebar.classList.remove("open");
    el.scrim.classList.remove("on");
  });

  // ── start ────────────────────────────────────────────────
  loadConversations();
  state.sessionId = uid();
  renderHistory();
  loadCorpusStatus();
  loadAccount();
  // The quick links are public addresses, but they are only useful once
  // somebody is signed in, so they are fetched with the account.
  api("/personal/links").then(function (links) {
    state.links = links;
  }).catch(function () { /* signed out; the panel asks for a sign-in */ });
  autoSize();
  el.input.focus();
})();
