"""Run a .sql file and print every result as a table (no sqlite3 CLI needed).

    python -m scripts.run_sql sql/reports.sql [path/to/invoices.db]
"""
import sqlite3
import sys
from pathlib import Path


def statements(sql: str):
    """Split on real statement ends (a ';' inside a comment or string does not count)."""
    buf = ""
    for line in sql.splitlines(keepends=True):
        buf += line
        if sqlite3.complete_statement(buf):
            yield buf.strip()
            buf = ""
    if buf.strip() and not all(l.strip().startswith("--") or not l.strip() for l in buf.splitlines()):
        yield buf.strip()


def run_file(conn: sqlite3.Connection, path) -> list[tuple[list[str], list[tuple]]]:
    out = []
    for st in statements(Path(path).read_text()):
        cur = conn.execute(st)
        if cur.description:
            out.append(([d[0] for d in cur.description], cur.fetchall()))
    return out


def render(cols, rows) -> str:
    cells = [[str(c) for c in cols]] + [["NULL" if v is None else str(v) for v in r] for r in rows]
    w = [max(len(r[i]) for r in cells) for i in range(len(cols))]
    line = lambda r: " | ".join(v.ljust(w[i]) for i, v in enumerate(r))
    return "\n".join([line(cells[0]), "-+-".join("-" * x for x in w)] + [line(r) for r in cells[1:]])


if __name__ == "__main__":
    db = sys.argv[2] if len(sys.argv) > 2 else "invoices.db"
    conn = sqlite3.connect(db)
    for cols, rows in run_file(conn, sys.argv[1]):
        print(render(cols, rows), "\n")
