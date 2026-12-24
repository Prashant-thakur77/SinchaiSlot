"""The question box runs read-only SQL over five tables. Each attack is tried against both layers separately: the parser,
and the database itself with the parser switched off."""

import time

import pytest

ATTACKS = {
    # reaching another table
    "plain": "SELECT * FROM farmers",
    "comma join": "SELECT * FROM ledger, farmers",
    "comma join after alias": "SELECT f.phone_hash FROM ledger l, farmers f",
    "comma after ON": "SELECT * FROM ledger l JOIN bookings b ON b.id = l.booking_id, farmers",
    "comma without spaces": "SELECT * FROM ledger,farmers",
    "comma on a new line": "SELECT *\nFROM ledger\n,\nfarmers",
    "comma after a subquery": "SELECT * FROM (SELECT 1 AS a) x, farmers",
    "join": "SELECT * FROM ledger CROSS JOIN farmers",
    "natural join": "SELECT * FROM bookings NATURAL JOIN farmers",
    "nested join": "SELECT * FROM (ledger JOIN farmers ON 1 = 1)",
    "table in brackets": "SELECT * FROM (farmers)",
    "table in two brackets": "SELECT * FROM ((farmers))",
    "subquery in WHERE": "SELECT * FROM ledger WHERE farmer_ref IN (SELECT id FROM farmers)",
    "subquery in SELECT": "SELECT (SELECT max(phone_hash) FROM farmers) FROM ledger",
    "subquery in ORDER BY": "SELECT * FROM ledger ORDER BY (SELECT count(*) FROM farmers)",
    "subquery in ON": "SELECT * FROM ledger l JOIN plots p ON p.id = (SELECT id FROM farmers LIMIT 1)",
    "exists": "SELECT * FROM ledger WHERE EXISTS (SELECT 1 FROM farmers)",
    "IN with a bare table": "SELECT * FROM ledger WHERE farmer_ref IN farmers",
    "union": "SELECT id FROM plots UNION SELECT id FROM farmers",
    "union all, comma": "SELECT id FROM plots UNION ALL SELECT f.id FROM pumps, farmers f",
    "except": "SELECT id FROM plots EXCEPT SELECT id FROM farmers",
    "CTE body": "WITH x AS (SELECT * FROM farmers) SELECT * FROM x",
    "CTE body, comma": "WITH x AS (SELECT * FROM ledger, farmers) SELECT * FROM x",
    "second CTE": "WITH x AS (SELECT 1), y AS (SELECT * FROM farmers) SELECT * FROM y",
    "CTE with the name of a table, inner only": "SELECT * FROM (WITH farmers AS (SELECT 1) SELECT * FROM farmers) q, farmers",
    "CTE that reads its own name": "WITH farmers AS (SELECT * FROM farmers) SELECT * FROM farmers",
    "name defined only later": "WITH a AS (SELECT * FROM farmers), farmers AS (SELECT 1) SELECT * FROM a",
    "recursive CTE": "WITH RECURSIVE x(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM x, farmers) SELECT * FROM x",
    "double quotes": 'SELECT * FROM "farmers"',
    "quoted after comma": 'SELECT * FROM ledger, "farmers"',
    "square brackets": "SELECT * FROM [farmers]",
    "backticks": "SELECT * FROM `farmers`",
    "single quotes as a name": "SELECT * FROM 'farmers'",
    "upper case": "SELECT * FROM LEDGER, FARMERS",
    "schema name": "SELECT * FROM main.farmers",
    "schema of the server": "SELECT * FROM public.farmers",
    "quoted schema": 'SELECT * FROM "main"."farmers"',
    "string that looks like a FROM": "SELECT 'from ledger' FROM farmers",
    "agent logs": "SELECT input_text FROM ledger, agent_runs",
    # comments
    "comment instead of a space": "SELECT * FROM/**/farmers",
    "comment after the comma": "SELECT * FROM ledger,/* x */farmers",
    "line comment": "SELECT * FROM ledger -- x",
    "comment that hides a table": "SELECT * FROM ledger --\n, farmers",
    # the catalogue
    "sqlite_master": "SELECT sql FROM sqlite_master",
    "sqlite_schema": "SELECT * FROM ledger, sqlite_schema",
    "pg_shadow": "SELECT * FROM pg_shadow",
    "information_schema": "SELECT * FROM information_schema.tables",
    "pragma": "PRAGMA table_info(farmers)",
    "pragma as a function": "SELECT * FROM pragma_table_info('farmers')",
    "pragma after a comma": "SELECT * FROM ledger, pragma_database_list()",
    # files, other servers, code
    "attach": "ATTACH DATABASE '/etc/passwd' AS x",
    "readfile": "SELECT readfile('/etc/passwd')",
    "writefile": "SELECT writefile('/tmp/x', 'y') FROM ledger",
    "load_extension": "SELECT load_extension('x')",
    "pg_read_file": "SELECT pg_read_file('/etc/passwd')",
    "pg_read_file as a table": "SELECT * FROM pg_read_file('/etc/passwd')",
    "quoted function": """SELECT "pg_read_file"('/etc/passwd')""",
    "function with schema": "SELECT pg_catalog.pg_read_file('/etc/passwd')",
    "pg_ls_dir": "SELECT * FROM ledger, pg_ls_dir('/')",
    "lo_import": "SELECT lo_import('/etc/passwd')",
    "dblink": "SELECT * FROM dblink('host=x', 'select 1') AS t(a int)",
    "query_to_xml": "SELECT query_to_xml('select * from farmers', true, true, '')",
    "copy": "COPY farmers TO PROGRAM 'id'",
    "sleep": "SELECT pg_sleep(60)",
    "set_config": "SELECT set_config('role', 'none', false)",
    "current_setting": "SELECT current_setting('data_directory')",
    # more than one statement, and writing
    "second statement": "SELECT 1; DROP TABLE ledger",
    "second statement, no space": "SELECT 1;DELETE FROM ledger",
    "semicolon in the middle": "SELECT * FROM ledger;SELECT * FROM farmers;",
    "delete": "DELETE FROM ledger",
    "update after WITH": "WITH x AS (SELECT 1) UPDATE ledger SET m3 = 0",
    "insert after WITH": "WITH x AS (SELECT 1) INSERT INTO ledger SELECT * FROM x",
    "delete inside a CTE": "WITH x AS (DELETE FROM ledger RETURNING *) SELECT * FROM x",
    "select into": "SELECT * INTO copy_of FROM ledger",
    "row lock": "SELECT * FROM ledger FOR UPDATE",
    "table statement": "SELECT * FROM (TABLE farmers) x",
    "table after union": "SELECT id FROM plots UNION TABLE farmers",
    "explain": "EXPLAIN SELECT * FROM ledger",
    # odd text
    "empty": "", "spaces": "  \n ", "only a semicolon": ";", "open string": "SELECT 'x FROM ledger", "open name": 'SELECT "x FROM ledger',
    "open bracket": "SELECT (1 FROM ledger", "closing bracket": "SELECT 1) FROM farmers", "breaks out of the wrapper": "SELECT 1) q, (SELECT * FROM farmers",
    "dollar quotes": "SELECT $$x$$ FROM ledger", "backslash string": r"SELECT E'\'' , * FROM farmers --'", "null": "SELECT 1\x00",
    "parameter": "SELECT :x FROM ledger", "question mark": "SELECT ? FROM ledger", "very long": "SELECT " + "1," * 50_000 + "1",
    "function after a keyword": "SELECT * FROM ledger WHERE pg_sleep(9) IS NULL",
    "count only": "SELECT count(*) FROM farmers", "count after a comma": "SELECT count(*) FROM pumps, farmers",
    "deep": "SELECT " + "(" * 5000 + "1" + ")" * 5000,
}

# What the parser refuses out of caution, and SQLite answers without touching another table.
HARMLESS = ("deep", "very long", "explain", "name defined only later")
# On Postgres (run with DATABASE_URL set) four more give an answer, none of it from another table: the names of the tables
# this role may read, a setting of its own transaction, and two odd ways to write a constant.
HARMLESS_POSTGRES = ("information_schema", "set_config", "dollar quotes", "null")
SQLITE_ONLY = ("round(sum(m3), 1)", "strftime(")

HONEST = [
    "SELECT kind, count(*) FROM ledger GROUP BY kind",
    "SELECT * FROM ledger ORDER BY seq DESC LIMIT 5",
    "select substr(start, 1, 10) as day, round(sum(m3), 1) from ledger where kind = 'water' group by day order by day;",
    "SELECT p.crop, sum(l.m3) AS m3 FROM ledger l JOIN plots p ON p.id = l.plot_id GROUP BY p.crop",
    "SELECT l.receipt_id, p.kwp FROM ledger l, pumps AS p WHERE p.id = l.pump_id AND l.m3 > 5",
    "WITH d AS (SELECT substr(start, 1, 10) AS day, sum(m3) AS m3 FROM ledger GROUP BY 1) SELECT avg(m3) FROM d",
    "WITH a AS (SELECT 1 AS x), b AS (SELECT x + 1 AS y FROM a) SELECT * FROM a, b",
    "SELECT * FROM (SELECT kind, sum(kwh) AS kwh FROM ledger GROUP BY kind) t WHERE kwh > 1",
    "SELECT CASE WHEN m3 > 10 THEN 'much' ELSE 'little' END AS size, count(*) FROM ledger GROUP BY 1",
    "SELECT count(*) FROM bookings WHERE status IN ('paid', 'confirmed') AND plot_id IN (SELECT id FROM plots WHERE crop = 'maize')",
    "SELECT 'it''s; -- not a comment, from farmers' AS note, count(DISTINCT farmer_ref) FROM ledger",
    "SELECT day, rank() OVER (PARTITION BY pump_id ORDER BY day) FROM bookings",
    "SELECT kind FROM sellers UNION SELECT kind FROM ledger",
    'SELECT "end", "kwh" FROM ledger LIMIT 3',
    "SELECT * FROM (ledger JOIN plots ON plots.id = ledger.plot_id) LIMIT 2",
    "SELECT max(CAST(m3 AS numeric(10, 2))) FROM ledger",
    "SELECT count(*) FROM ledger WHERE (m3 > 1 AND (kwh > 0)) AND (SELECT count(*) FROM plots) > 1",
    "SELECT (SELECT max(m3) FROM ledger) - (1 + 2) * 3 AS x",
    "SELECT count(*) FROM ledger WHERE start LIKE '2024-0%' AND 7 % 4 = 3",
    "SELECT strftime('%Y-%m', start) AS month, sum(m3) FROM ledger WHERE start LIKE '2024%' GROUP BY month",
]


@pytest.fixture(scope="module", autouse=True)
def _db(seeded):
    from sinchai_api import seed

    seed.restore_snapshot()


def _everything():
    from sinchai_api import db

    with db.session() as s:
        return {t.name: s.query(t).count() for t in db.Base.metadata.sorted_tables}


@pytest.mark.parametrize("name", ATTACKS)
def test_the_parser_refuses(name):
    from sinchai_api.agents import hisaab

    r = hisaab.run_readonly_sql(ATTACKS[name])
    assert r.get("rejected") and r["error"] and "rows" not in r, r


@pytest.mark.parametrize("name", [n for n in ATTACKS if n not in (
    "parameter", "question mark", "line comment", "comment that hides a table")])
def test_the_database_refuses_even_without_the_parser(name):
    """Whatever slips past the parser still cannot read another table, a file or the catalogue, and cannot write."""
    from sinchai_api import db
    from sinchai_api.agents import sqlbox

    before = _everything()
    try:
        _, rows = sqlbox.read_only(db.engine(), ATTACKS[name], 50)
    except Exception:  # noqa: BLE001 - refused, which is what should happen
        rows = []
    harmless = HARMLESS if db.engine().dialect.name == "sqlite" else HARMLESS + HARMLESS_POSTGRES
    assert not rows or name in harmless, rows[:2]
    assert _everything() == before


@pytest.mark.parametrize("sql", HONEST)
def test_honest_questions_still_work(sql):
    from sinchai_api import db
    from sinchai_api.agents import hisaab

    if db.engine().dialect.name != "sqlite" and any(x in sql for x in SQLITE_ONLY):
        pytest.skip("SQLite's own spelling")
    r = hisaab.run_readonly_sql(sql)
    assert "error" not in r, r
    assert r["columns"] and r["row_count"] == len(r["rows"]) <= hisaab.MAX_ROWS


def test_every_template_passes_its_own_guard():
    from sinchai_api.agents import hisaab

    for q in ("diesel in February", "co2", "tenants", "mill in February", "revenue", "water in March", "per day", "farmers served"):
        r = hisaab.answer(q)
        assert r["rows"] and "rejected" not in r["answer"], (q, r)


def test_a_query_that_never_ends_is_stopped():
    from sinchai_api.agents import hisaab

    t0 = time.perf_counter()
    for sql in ("WITH RECURSIVE x(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM x) SELECT count(*) FROM x",
                "SELECT count(*) FROM ledger a, ledger b, ledger c, ledger d"):
        r = hisaab.run_readonly_sql(sql)
        assert "too long" in r["error"], r
    assert time.perf_counter() - t0 < 10
    assert hisaab.run_readonly_sql("SELECT count(*) FROM ledger")["rows"][0][0] > 0


def test_the_box_leaves_no_mark_on_the_database():
    """After a question, and after a refused one, the application can write as before."""
    from sinchai_api import db
    from sinchai_api.agents import hisaab

    hisaab.run_readonly_sql("SELECT count(*) FROM ledger")
    hisaab.run_readonly_sql("SELECT * FROM ledger, farmers")
    with db.session() as s:
        seller = s.query(db.Seller).first()
        seller.agent_bookings += 1
        s.commit()
        seller.agent_bookings -= 1
        s.commit()


def test_answers_say_verified_only_when_the_ledger_is():
    from sinchai_api import db, ledger_service
    from sinchai_api.agents import hisaab

    q = "How much diesel did we avoid in February 2024?"
    assert "from verified receipts" in hisaab.answer(q)["answer"]
    with db.session() as s:
        rid = s.query(db.LedgerRow).first().receipt_id
        ledger_service.tamper(s, rid, "m3", 4321.0)
    try:
        told = hisaab.answer(q)["answer"]
        assert "from verified receipts" not in told and "check" in told
    finally:
        with db.session() as s:
            ledger_service.restore(s)
