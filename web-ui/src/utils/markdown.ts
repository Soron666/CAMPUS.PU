/** Render the answer text as HTML, exactly like the old interface did. */

export function escapeHtml(s: string): string {
  return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
    return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] as string;
  });
}

function inline(text: string): string {
  let html = escapeHtml(text);
  // bold **text** or __text__
  html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  html = html.replace(/__([^_]+)__/g, '<strong>$1</strong>');
  // italic *text* or _text_
  html = html.replace(/\*([^*]+)\*/g, '<em>$1</em>');
  html = html.replace(/_([^_]+)_/g, '<em>$1</em>');
  // inline code `text`
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>');
  // links [text](url)
  html = html.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
  return html;
}

export function renderMarkdown(text: string): string {
  const lines = String(text || '').split('\n');
  const out: string[] = [];
  let inList = false;
  let listTag = '';
  let inCode = false;
  let codeLines: string[] = [];

  const closeList = () => {
    if (inList) {
      out.push('</' + listTag + '>');
      inList = false;
      listTag = '';
    }
  };
  const closeCode = () => {
    if (inCode) {
      out.push('<pre><code>' + escapeHtml(codeLines.join('\n')) + '</code></pre>');
      inCode = false;
      codeLines = [];
    }
  };

  for (const raw of lines) {
    const line = raw;
    const trimmed = line.trim();

    if (trimmed.startsWith('```')) {
      if (inCode) {
        closeCode();
      } else {
        closeList();
        inCode = true;
      }
      continue;
    }
    if (inCode) {
      codeLines.push(line);
      continue;
    }

    if (!trimmed) {
      closeList();
      out.push('');
      continue;
    }

    // headings
    const h = trimmed.match(/^(#{1,6})\s+(.*)$/);
    if (h) {
      closeList();
      const level = Math.min(h[1].length, 3);
      out.push('<h' + level + '>' + inline(h[2]) + '</h' + level + '>');
      continue;
    }

    // horizontal rule
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      closeList();
      out.push('<hr>');
      continue;
    }

    // blockquote
    if (trimmed.startsWith('>')) {
      closeList();
      out.push('<blockquote>' + inline(trimmed.replace(/^>\s?/, '')) + '</blockquote>');
      continue;
    }

    // unordered list
    const ul = trimmed.match(/^[-*+]\s+(.*)$/);
    if (ul) {
      if (!inList || listTag !== 'ul') {
        closeList();
        out.push('<ul>');
        inList = true;
        listTag = 'ul';
      }
      out.push('<li>' + inline(ul[1]) + '</li>');
      continue;
    }

    // ordered list
    const ol = trimmed.match(/^\d+[.)]\s+(.*)$/);
    if (ol) {
      if (!inList || listTag !== 'ol') {
        closeList();
        out.push('<ol>');
        inList = true;
        listTag = 'ol';
      }
      out.push('<li>' + inline(ol[1]) + '</li>');
      continue;
    }

    closeList();
    out.push('<p>' + inline(trimmed) + '</p>');
  }

  closeList();
  closeCode();
  return out.join('\n');
}

/** Decorate citations like the old interface: [S1] becomes a clickable chip. */
export function decorateCitations(html: string): string {
  return html.replace(/\[(S\d+)\]/g, '<button class="cite" data-label="$1">[$1]</button>');
}

export function renderAnswer(text: string): string {
  return decorateCitations(renderMarkdown(text));
}
