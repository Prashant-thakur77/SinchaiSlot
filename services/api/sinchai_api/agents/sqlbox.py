"""Read-only SQL over a few tables, for the question box. Two independent layers:

1. `check()` reads the query token by token and works out every table and function it uses, whatever the spelling: comma
   joins, subqueries, common table expressions, quoted names, unions. Anything it does not understand is refused.
2. `read_only()` lets the database itself enforce the same limits. SQLite: a read-only connection that asks an authorizer
   about every table and function. Postgres: a read-only transaction under a role that may read only these tables.
   Both stop a query that runs too long.
"""

from __future__ import annotations

import logging
import re
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Engine, text

from .. import db

log = logging.getLogger("sinchai.sqlbox")
MAX_SQL, MAX_DEPTH, TIME_LIMIT_S = 5_000, 30, 2.0

FUNCTIONS = frozenset(
    ["count", "sum", "avg", "min", "max", "total", "round", "abs", "sign", "floor", "ceil", "ceiling", "sqrt", "coalesce", "ifnull", "nullif", "iif", "substr", "substring", "length", "upper", "lower", "trim", "ltrim", "rtrim", "instr", "group_concat", "string_agg", "date", "time", "datetime", "julianday", "strftime", "to_char", "to_date", "date_trunc", "date_part", "row_number", "rank", "dense_rank", "percent_rank", "cume_dist", "ntile", "lag", "lead", "first_value", "last_value", "nth_value"])
TYPES = frozenset(["numeric", "decimal", "varchar", "char", "character", "float"])  # as in CAST(x AS numeric(10, 2))
OPERATORS = frozenset(("like", "glob", "->", "->>"))  # SQLite reports these operators as functions
BEFORE_BRACKET = frozenset(
    ["select", "from", "where", "and", "or", "not", "in", "exists", "on", "as", "by", "having", "when", "then", "else", "case", "between", "like", "glob", "is", "distinct", "all", "any", "some", "cast", "union", "intersect", "except", "values", "over", "filter", "partition", "limit", "offset", "join", "using", "within"])
REFUSED = frozenset(
    ["insert", "update", "delete", "merge", "drop", "alter", "create", "attach", "detach", "pragma", "vacuum", "reindex", "analyze", "explain", "show", "grant", "revoke", "truncate", "copy", "call", "do", "execute", "prepare", "deallocate", "declare", "fetch", "into", "set", "reset", "lock", "table", "tablesample", "listen", "notify", "load", "begin", "commit", "rollback", "savepoint", "release", "returning", "for", "lateral"])
FROM_ENDS = frozenset(["where", "group", "having", "order", "limit", "offset", "window", "union", "intersect", "except", "select"])

_TOKEN = re.compile(r"""
    (?P<space>\s+)
  | (?P<comment>--|/\*)
  | (?P<text>'(?:[^']|'')*')
  | (?P<name>"(?:[^"]|"")+"|`(?:[^`]|``)+`|\[[^\]]+\])
  | (?P<number>(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?(?![A-Za-z_0-9]))
  | (?P<word>[A-Za-z_\u0080-\uffff][A-Za-z_0-9\u0080-\uffff]*)
  | (?P<op><=|>=|<>|!=|==|\|\||[-+*/%<>=.,()])
""", re.X)


class Refused(ValueError):
    pass


@dataclass(frozen=True)
class Token:
    kind: str  # word, name (quoted), text, number, op, end
    value: str  # words and names in lower case, names without their quotes


def tokens(sql: str) -> list[Token]:
    out, i = [], 0
    while i < len(sql):
        m = _TOKEN.match(sql, i)
        if m is None:
            raise Refused("only one statement is allowed" if sql[i] == ";" else f"not understood near {sql[i:i + 12]!r}")
        kind, v = str(m.lastgroup), m.group()
        if kind == "comment":
            raise Refused("comments are not allowed")
        if kind == "text" and out and out[-1].kind == "word" and not sql[i - 1].isspace():
            raise Refused("strings with a prefix are not allowed")  # E'..' has other rules about where it ends
        if kind == "name":
            q = v[-1]
            v = v[1:-1].replace(q * 2, q).lower()
        if kind != "space":
            out.append(Token(kind, v.lower() if kind == "word" else v))
        i = m.end()
    return [*out, Token("end", "")]


@dataclass
class _Reader:
    toks: list[Token]
    allowed: frozenset[str]
    i: int = 0
    tables: set[str] = field(default_factory=set)

    @property
    def now(self) -> Token:
        return self.toks[self.i]

    def is_(self, *values: str) -> bool:
        return self.now.kind in ("word", "op") and self.now.value in values

    def take(self, *values: str) -> Token:
        t = self.now
        if values and not self.is_(*values):
            raise Refused(f"expected {values[0]!r} near {t.value[:20]!r}")
        self.i += 1
        return t

    def name(self) -> str:
        if self.now.kind not in ("word", "name"):
            raise Refused(f"expected a name near {self.now.value[:20]!r}")
        return self.take().value

    def bracket(self, known: frozenset[str], depth: int, source: bool = False) -> None:
        self.take("(")
        if depth > MAX_DEPTH:
            raise Refused("too many brackets inside each other")
        if self.is_("select", "with"):
            self.query(known, depth + 1)
        else:
            self.body(known, depth + 1, source)
        self.take(")")

    def query(self, known: frozenset[str], depth: int) -> None:
        """A SELECT, with the common table expressions in front of it. Each one is known only after its own end, or
        inside itself when RECURSIVE is said; before that the same name means the real table."""
        if self.is_("with"):
            self.take()
            recursive = self.is_("recursive") and bool(self.take())
            while True:
                n = self.name()
                if self.is_("("):
                    self.bracket(known, depth)
                self.take("as")
                if self.is_("not"):
                    self.take()
                if self.is_("materialized"):
                    self.take()
                if not (self.is_("(") and self.toks[self.i + 1].value in ("select", "with")):
                    raise Refused("only SELECT queries are allowed")
                self.bracket(known | {n} if recursive else known, depth)
                known = known | {n}
                if not self.is_(","):
                    break
                self.take()
        if not self.is_("select"):
            raise Refused("only SELECT queries are allowed")
        self.body(known, depth, False)

    def source(self, known: frozenset[str], depth: int) -> None:
        """What stands after FROM, JOIN or a comma between them: a table, or something in brackets."""
        if self.is_("("):
            return self.bracket(known, depth, source=True)
        n = self.name()
        if self.is_("("):
            raise Refused(f"function not allowed: {n}")
        if self.is_("."):
            raise Refused(f"table not allowed: {n}.{self.toks[self.i + 1].value}")
        if n not in known:
            if n not in self.allowed:
                raise Refused(f"table not allowed: {n}")
            self.tables.add(n)

    def body(self, known: frozenset[str], depth: int, in_from: bool) -> None:
        """Everything up to the closing bracket of this level (or the end)."""
        if in_from:
            self.source(known, depth)
        while not (self.now.kind == "end" or self.is_(")")):
            if self.is_("("):
                before = self.toks[self.i - 1]
                named = before.kind == "name" or before.kind == "word" and before.value not in BEFORE_BRACKET
                if named and (self.toks[self.i - 2] == Token("op", ".") or before.value not in FUNCTIONS | TYPES):
                    raise Refused(f"function not allowed: {before.value}")
                self.bracket(known, depth)
                continue
            t = self.take()
            word = t.value if t.kind == "word" else ""
            if word in REFUSED:
                raise Refused(f"write or admin keywords are not allowed: {word}")
            if word == "with":
                raise Refused("WITH is allowed only at the start of a query")
            if word == "in" and not self.is_("("):
                raise Refused("IN needs a list or a query in brackets")
            if word in FROM_ENDS:
                in_from = False
            elif word in ("from", "join") or in_from and t == Token("op", ","):
                in_from = True
                self.source(known, depth)


def check(sql: str, max_rows: int) -> str:
    """The query, limited to `max_rows`, or `Refused` with the reason."""
    s = sql.strip().removesuffix(";").strip()
    if len(s) > MAX_SQL:
        raise Refused("the query is too long")
    r = _Reader(tokens(s), frozenset(db.ANALYST_TABLES))
    r.query(frozenset(), 0)
    if r.now.kind != "end":
        raise Refused(f"not understood near {r.now.value[:20]!r}")
    last = [t.kind if t.kind == "number" else t.value for t in r.toks[-3:-1]]
    return s if last == ["limit", "number"] else f"SELECT * FROM ({s}) AS q LIMIT {max_rows}"


# ---------------------------------------------------------------- the database's own limits

def _authorizer(real: set[str]) -> Callable[..., int]:
    """`real`: everything that exists in the file. SQLite also asks about names a query gives to its own subqueries."""
    def ask(action: int, a: str | None, b: str | None, database: str | None, _inner: str | None) -> int:
        name = (a or "").lower()
        ok = (action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_RECURSIVE)
              or action == sqlite3.SQLITE_READ and (name in db.ANALYST_TABLES or database is None and not b and name not in real
                                                    and not name.startswith(("sqlite_", "pragma_")))
              or action == sqlite3.SQLITE_FUNCTION and (b or "").lower() in FUNCTIONS | OPERATORS)
        return sqlite3.SQLITE_OK if ok else sqlite3.SQLITE_DENY
    return ask


def _sqlite(path: str, sql: str, max_rows: int) -> tuple[list[str], list[tuple]]:
    from pathlib import Path

    c = sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True, timeout=TIME_LIMIT_S)
    try:
        c.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)
        c.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
        c.execute("PRAGMA query_only = ON")
        real = {str(n).lower() for (n,) in c.execute("SELECT name FROM sqlite_master")}
        until = time.monotonic() + TIME_LIMIT_S
        c.set_progress_handler(lambda: time.monotonic() > until, 10_000)
        c.set_authorizer(_authorizer(real))
        cur = c.execute(sql)
        return [d[0] for d in cur.description or ()], cur.fetchmany(max_rows)
    except sqlite3.OperationalError as e:
        if "interrupted" in str(e):
            raise Refused("the query takes too long") from e
        raise
    finally:
        c.close()


def _postgres(eng: Engine, sql: str, max_rows: int) -> tuple[list[str], list[tuple]]:
    from sqlalchemy.exc import DBAPIError

    with eng.connect() as c, c.begin() as tx:
        c.execute(text("SET TRANSACTION READ ONLY"))
        c.execute(text(f"SET LOCAL statement_timeout = {int(TIME_LIMIT_S * 1000)}"))
        try:
            with c.begin_nested():
                c.execute(text("SET LOCAL ROLE sinchai_analyst"))
        except DBAPIError:  # a server where we may not create roles: the parser and the read-only transaction remain
            log.warning("the role sinchai_analyst is missing; the question box reads with the application's own rights")
        try:
            res = c.exec_driver_sql(sql.replace("%", "%%"))  # to the driver a single % starts a parameter
            return list(res.keys()), [tuple(r) for r in res.fetchmany(max_rows)]
        except DBAPIError as e:
            if "statement timeout" in str(e.orig):
                raise Refused("the query takes too long") from e
            raise ValueError(str(e.orig)) from e
        finally:
            tx.rollback()  # also ends the role and the time limit


def read_only(eng: Engine, sql: str, max_rows: int) -> tuple[list[str], list[tuple[Any, ...]]]:
    if eng.dialect.name == "sqlite":
        return _sqlite(str(eng.url.database), sql, max_rows)
    return _postgres(eng, sql, max_rows)
