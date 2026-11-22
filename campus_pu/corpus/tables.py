"""Reading a table as a table.

The university publishes its fee schedules, its credit distribution and
its programme lists as HTML tables.  Stripped to plain text, a table
becomes a run of numbers with no labels:

    BSc in CSE 134+6 4,700/- 747,800/- 684,820 653,330 590,350 ...

Nothing in that sentence says which amount is the total fee, which is the
per-credit fee, and which is a scholarship at which grade band.  The
assistant, reading only that, answers with a list of numbers -- which is
what it did, and it is not a formatting problem in the answer: it is the
*question* that had lost its shape.

So the tables are read as tables.  The grid is resolved with
``rowspan`` and ``colspan`` -- the university's fee table has four
header cells that span two rows and one that spans seven columns -- and
each row is written as labelled pairs:

    Program: BSc in CSE; Credit Hours: 134+6; Per Credit (BDT): 4,700/-;
    Total Fee (BDT): 747,800/-; Merit Scholarship (BDT): 684,820
    (6.00-6.99 10%), 653,330 (7.00-7.99 15%), ...

That is a fact, and it can be quoted in a sentence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

__all__ = ["table_rows", "expand_tables", "TableCell"]


@dataclass
class TableCell:
    """One cell of a table, with the spans it occupies."""

    text: str
    rowspan: int = 1
    colspan: int = 1
    is_header: bool = False


#: A cell that holds a bare figure -- "140", "4,700/-", "134+6", "10%".
#: A row of nothing but figures is a row of data; a row of nothing but
#: labels is a header, and the distinction is what tells the reader
#: where the column names stop and the records begin.
_BARE_FIGURE = re.compile(r"^[\d][\d,./\-+\s%*()]*$")


def _looks_like_a_value(text: str) -> bool:
    """Whether a cell holds a figure rather than a label.

    A cell with letters in it is a label whatever else it holds.  A
    cell of digits and punctuation is a figure -- unless it is more than
    one thing at once, like the fee table's "6.00-6.99 10%", which is a
    grade band and a percentage and therefore a label.
    """

    stripped = (text or "").strip()
    if not stripped:
        return False
    if re.search(r"[A-Za-z]", stripped):
        return False
    if len(stripped.split()) > 1:
        return False
    return bool(_BARE_FIGURE.match(stripped))


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = (
        text.replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
        .replace("&nbsp;", " ")
    )
    return " ".join(text.split())


def _parse_cells(row_html: str) -> list[TableCell]:
    """The cells of one ``<tr>``."""

    cells: list[TableCell] = []
    for match in re.finditer(r"<t([dh])(\b[^>]*)>(.*?)</t\1>", row_html, re.S | re.I):
        tag, attrs, inner = match.group(1).lower(), match.group(2), match.group(3)
        text = _clean(re.sub(r"<[^>]+>", " ", inner))
        rowspan = _span(attrs, "rowspan")
        colspan = _span(attrs, "colspan")
        cells.append(
            TableCell(
                text=text,
                rowspan=rowspan,
                colspan=colspan,
                is_header=(tag == "h"),
            )
        )
    return cells


def _span(attrs: str, name: str) -> int:
    match = re.search(rf'{name}\s*=\s*["\']?(\d+)', attrs or "", re.I)
    if not match:
        return 1
    try:
        value = int(match.group(1))
    except ValueError:
        return 1
    return max(1, value)


def _resolve_grid(rows: list[list[TableCell]]) -> list[list[TableCell | None]]:
    """Place the cells on a grid, honouring ``rowspan`` and ``colspan``.

    A cell with ``colspan="7"`` covers seven columns of its row, and a
    cell with ``rowspan="2"`` covers two rows of its column.  Without
    this the columns of the university's fee table simply do not line
    up, and the reader cannot tell a fee from a scholarship.
    """

    width = 0
    occupied: list[list[bool]] = []
    placed: list[list[TableCell | None]] = []

    for row_index, row in enumerate(rows):
        while len(occupied) <= row_index:
            occupied.append([])
            placed.append([])
        column = 0
        for cell in row:
            while column < len(occupied[row_index]) and occupied[row_index][column]:
                column += 1
            for row_offset in range(cell.rowspan):
                target = row_index + row_offset
                while len(occupied) <= target:
                    occupied.append([])
                    placed.append([])
                while len(occupied[target]) < column + cell.colspan:
                    occupied[target].append(False)
                    placed[target].append(None)
            for row_offset in range(cell.rowspan):
                target = row_index + row_offset
                for column_offset in range(cell.colspan):
                    occupied[target][column + column_offset] = True
                    placed[target][column + column_offset] = cell
            column += cell.colspan
            width = max(width, column)

    # Make every row the same width.
    for row in placed:
        while len(row) < width:
            row.append(None)

    return placed


def _header_depth(grid: list[list[TableCell | None]]) -> int:
    """How many rows at the top of the table are header rows.

    The first row is always a header.  A further row is a header too
    when it holds no figures -- that is the case for the second row of
    the fee table, which lists the grade bands the scholarship columns
    apply to.
    """

    if not grid:
        return 0
    depth = 1
    for row in grid[1:]:
        cells = [cell for cell in row if cell is not None]
        if not cells:
            break
        if any(_looks_like_a_value(cell.text) for cell in cells):
            break
        depth += 1
    return depth


def _header_stacks(
    grid: list[list[TableCell | None]], depth: int
) -> list[list[str]]:
    """For each column, the labels that apply to it, top to bottom."""

    if not grid:
        return []
    width = len(grid[0])
    stacks: list[list[str]] = []
    for column in range(width):
        labels: list[str] = []
        for row_index in range(min(depth, len(grid))):
            cell = grid[row_index][column] if column < len(grid[row_index]) else None
            if cell is None or not cell.text:
                continue
            # A cell that spans rows appears once per row; say it once.
            if labels and labels[-1] == cell.text:
                continue
            labels.append(cell.text)
        stacks.append(labels)
    return stacks


def table_rows(table_html: str) -> list[str]:
    """The rows of one table, written as labelled pairs.

    A table with no header, or a table of one row, is written as it
    stands -- there is nothing to label it with.
    """

    row_htmls = re.findall(r"<tr\b.*?</tr>", table_html, re.S | re.I)
    if not row_htmls:
        return []

    rows = [_parse_cells(row_html) for row_html in row_htmls]
    rows = [row for row in rows if any(cell.text for cell in row)]
    if not rows:
        return []

    grid = _resolve_grid(rows)
    depth = _header_depth(grid)
    if depth >= len(grid):
        # Everything looks like a header -- there are no data rows.
        depth = 1 if len(grid) > 1 else 0

    if depth == 0:
        return [
            " | ".join(cell.text for cell in row if cell.text)
            for row in rows
            if any(cell.text for cell in row)
        ]

    stacks = _header_stacks(grid, depth)
    if not stacks:
        return []

    out: list[str] = []
    for row_index in range(depth, len(grid)):
        row = grid[row_index]
        values = [
            (row[column].text if column < len(row) and row[column] else "")
            for column in range(len(stacks))
        ]
        if not any(values):
            continue

        parts: list[str] = []
        column = 0
        while column < len(values):
            top = stacks[column][0] if stacks[column] else ""
            # Group the columns that share a top label: the fee table's
            # seven scholarship columns all sit under one heading.
            group_end = column
            while (
                group_end + 1 < len(values)
                and stacks[group_end + 1]
                and stacks[group_end + 1][0] == top
                and top
            ):
                group_end += 1

            group_values: list[str] = []
            for position in range(column, group_end + 1):
                value = values[position].strip()
                if not value:
                    continue
                extra = stacks[position][1:] if len(stacks[position]) > 1 else []
                if extra:
                    group_values.append(f"{value} ({', '.join(extra)})")
                else:
                    group_values.append(value)

            if group_values:
                label = top or "Value"
                if len(group_values) == 1:
                    parts.append(f"{label}: {group_values[0]}")
                else:
                    parts.append(f"{label}: {', '.join(group_values)}")
            column = group_end + 1

        if parts:
            out.append("; ".join(parts))

    return out


def expand_tables(html: str) -> str:
    """Replace every table with its rows, written as labelled text.

    The rows become ordinary blocks in the text stream, so the rest of
    the extractor does not need to know that tables exist.
    """

    def replace(match: re.Match[str]) -> str:
        rows = table_rows(match.group(0))
        if not rows:
            return ""
        return "".join(f"<div>{row}</div>" for row in rows)

    return re.sub(r"<table\b.*?</table>", replace, html, flags=re.S | re.I)
