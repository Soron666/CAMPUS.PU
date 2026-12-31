/**
 * Render the answer text as HTML, exactly like the old interface did.
 */

export function escapeHtml(s: string): string {
  return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
    return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] as string;
  });
}

function isRelativeUrl(url: string): boolean {
  const u = url.trim().toLowerCase();
  return u.startsWith('/') || u.startsWith('#') || u.startsWith('./') || u.startsWith('../');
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
  // links [text](url) — keep relative/internal links in the same tab
  html = html.replace(/\[([^\]]+)\]\(([^)]+)\)/g, (_, label, url) => {
    const target = isRelativeUrl(url) ? '' : ' target="_blank" rel="noopener noreferrer"';
    return '<a href="' + escapeHtml(url) + '"' + target + '>' + label + '</a>';
  });
  return html;
}

function parseTable(lines: string[], start: number): { html: string; next: number } | null {
  const headerLine = lines[start].trim();
  const sepLine = lines[start + 1]?.trim() || '';
  if (!headerLine.startsWith('|') || !sepLine.startsWith('|')) return null;
  if (!/^\|?\s*[-:]+\s*(\|\s*[-:]+\s*)*\|?$/.test(sepLine)) return null;

  const headerCells = headerLine.split('|').slice(1, -1).map(c => c.trim());
  const aligns = sepLine.split('|').slice(1, -1).map(c => {
    const t = c.trim();
    if (t.startsWith(':') && t.endsWith(':')) return 'center';
    if (t.endsWith(':')) return 'right';
    return 'left';
  });

  let i = start + 2;
  const rows: string[][] = [];
  while (i < lines.length) {
    const l = lines[i].trim();
    if (!l.startsWith('|')) break;
    const cells = l.split('|').slice(1, -1).map(c => c.trim());
    if (cells.length === headerCells.length) rows.push(cells);
    else break;
    i++;
  }
  if (rows.length === 0) return null;

  let html = '<div class="md-table-wrap"><table class="md-table"><thead><tr>';
  headerCells.forEach((cell, idx) => {
    const a = aligns[idx] ? ' style="text-align:' + aligns[idx] + '"' : '';
    html += '<th' + a + '>' + inline(cell) + '</th>';
  });
  html += '</tr></thead><tbody>';
  rows.forEach(row => {
    html += '<tr>';
    row.forEach((cell, idx) => {
      const a = aligns[idx] ? ' style="text-align:' + aligns[idx] + '"' : '';
      html += '<td' + a + '>' + inline(cell) + '</td>';
    });
    html += '</tr>';
  });
  html += '</tbody></table></div>';
  return { html, next: i };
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

  let i = 0;
  while (i < lines.length) {
    const raw = lines[i];
    const line = raw;
    const trimmed = line.trim();

    // fenced code
    if (trimmed.startsWith('```')) {
      if (inCode) {
        closeCode();
      } else {
        closeList();
        inCode = true;
      }
      i++;
      continue;
    }
    if (inCode) {
      codeLines.push(line);
      i++;
      continue;
    }

    if (!trimmed) {
      closeList();
      out.push('');
      i++;
      continue;
    }

    // pipe table
    const table = parseTable(lines, i);
    if (table) {
      closeList();
      out.push(table.html);
      i = table.next;
      continue;
    }

    // headings
    const h = trimmed.match(/^(#{1,6})\s+(.*)$/);
    if (h) {
      closeList();
      const level = Math.min(h[1].length, 3);
      out.push('<h' + level + '>' + inline(h[2]) + '</h' + level + '>');
      i++;
      continue;
    }

    // horizontal rule
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      closeList();
      out.push('<hr>');
      i++;
      continue;
    }

    // blockquote
    if (trimmed.startsWith('>')) {
      closeList();
      out.push('<blockquote>' + inline(trimmed.replace(/^>\s?/, '')) + '</blockquote>');
      i++;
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
      i++;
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
      i++;
      continue;
    }

    closeList();
    out.push('<p>' + inline(trimmed) + '</p>');
    i++;
  }

  closeList();
  closeCode();
  return out.join('\n');
}

/** Decorate citations like the old interface: [S1] and [P1] become clickable chips. */
export function decorateCitations(html: string): string {
  return html.replace(/\[([SP]\d+)\]/g, '<button class="cite" data-label="$1">[$1]</button>');
}

export function renderAnswer(text: string): string {
  return decorateCitations(renderMarkdown(text));
}
