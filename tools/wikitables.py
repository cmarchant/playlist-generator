"""Reads the tables on a rendered Wikipedia page into rows of cell text,
with cells merged across rows (rowspan) repeated in each row they cover."""
import html.parser
import re


class _Tables(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []      # each: list of rows; each row: list of (text, is_header)
        self.stack = []       # tables being read (nested tables have their own)
        self.cell = None
        self.skip = 0         # inside <sup> (footnote marks) or <style>

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("sup", "style") or "display:none" in (a.get("style") or ""):
            if tag in ("sup", "style", "span"):
                self.skip += 1
                self._skiptag = getattr(self, "_skiptag", []) + [tag]
            return
        if tag == "table":
            self.stack.append({"rows": [], "pending": {}})
        elif not self.stack:
            return
        elif tag == "tr":
            self.stack[-1]["rows"].append([])
        elif tag in ("td", "th"):
            self.cell = {"text": [], "header": tag == "th",
                         "rowspan": int(re.sub(r"\D", "", a.get("rowspan") or "1") or 1),
                         "colspan": int(re.sub(r"\D", "", a.get("colspan") or "1") or 1)}
        elif tag == "br" and self.cell is not None:
            self.cell["text"].append(" ")

    def handle_endtag(self, tag):
        if getattr(self, "_skiptag", None) and tag == self._skiptag[-1]:
            self._skiptag.pop()
            self.skip -= 1
            return
        if not self.stack:
            return
        if tag in ("td", "th") and self.cell is not None:
            t = self.stack[-1]
            if not t["rows"]:
                t["rows"].append([])
            text = re.sub(r"\s+", " ", "".join(self.cell["text"])).strip()
            for _ in range(self.cell["colspan"]):
                t["rows"][-1].append((text, self.cell["header"], self.cell["rowspan"]))
            self.cell = None
        elif tag == "table":
            t = self.stack.pop()
            self.tables.append(_expand(t["rows"]))

    def handle_data(self, data):
        if self.cell is not None and not self.skip:
            self.cell["text"].append(data)


def _expand(rows):
    """Fill in cells merged down from rows above."""
    out, carry = [], {}   # carry: column -> (cell, rows left)
    for raw in rows:
        row, col, cells = [], 0, list(raw)
        while cells or any(c >= col for c in carry):
            if col in carry:
                cell, left = carry[col]
                row.append(cell)
                if left > 1:
                    carry[col] = (cell, left - 1)
                else:
                    del carry[col]
            elif cells:
                text, header, span = cells.pop(0)
                row.append((text, header))
                if span > 1:
                    carry[col] = ((text, header), span - 1)
            else:
                break
            col += 1
        out.append(row)
    return out


def tables(page_html):
    p = _Tables()
    p.feed(page_html)
    return p.tables
