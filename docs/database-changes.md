# NS4E — Database changes (review log)

This file collects the changes we decide during the table-by-table review of `Database.md`.
Each change explains **what**, **why**, **how to do it**, and **what you learn** from it.

> Status legend: 📝 proposed · ✅ approved · 🛠️ applied
> **Status on 15 Dec 2026: all 45 changes approved by Lyn (✅) and applied (🛠️)** in `database/init/01_schema.sql` (schema v2), the demo seed, the API and the simulator.
> How each one was applied, and the few points that differ from the text below, are listed in "Application notes" at the end.

---

## Table 1 — `USER`

Current design:

| Column | Type | Note |
| --- | --- | --- |
| `id` | bigint | primary key |
| `username` | string | |
| `email` | string | unique |
| `password_hash` | string | |

### Change 1 — Rename `USER` to `app_user` ✅

**What.** Rename the table `USER` to `app_user`.

**Why.** In PostgreSQL, `user` is a *reserved word*: a word the SQL language already uses for itself.
`SELECT user;` doesn't read a table. It returns the name of the database account that is connected (for example `postgres`).
So if the table is called `user`:

```sql
SELECT * FROM user;      -- ❌ syntax error: PostgreSQL reads "user" as the keyword
SELECT * FROM "user";    -- ✅ works, but only with the double quotes
```

You would have to remember the quotes in **every** query, migration and ORM mapping.
If you forget them once, you get a confusing error.
Analogy: it's like naming your dog "Sit". Every time you call it, it gets mixed up with the command.

**How.**

```sql
-- Only if the table already exists; otherwise just create it with the new name.
ALTER TABLE "user" RENAME TO app_user;
```

The foreign key `COMPANY.admin_id` keeps working, because PostgreSQL follows the table, not its name.

- **Risk:** low. Code that still says `"user"` breaks until it's updated.
- **Rollback:** `ALTER TABLE app_user RENAME TO "user";`

**What you learn.**
- Reserved words: a few names (`user`, `order`, `group`, `table`, `select`…) are part of SQL itself. Avoid them as table or column names.
- Common naming conventions: `app_user`, or plural table names like `users`.
- To go further: look up "PostgreSQL SQL Key Words" in the official docs (Appendix C).

---

### Change 2 — Email unique regardless of capitals ✅

**What.** Make sure two accounts can't have the same email written with different capital letters.

**Why.** Emails *can* contain capital letters. People type `Lyn.Rammal@Gmail.com` or `LYN@x.com`, and phone keyboards often capitalise the first letter automatically.
In practice, mail providers treat all these spellings as the same mailbox.
A plain `UNIQUE` rule compares the text exactly, letter by letter, so for the database:

```
'Lyn@x.com'  ≠  'lyn@x.com'   → both are accepted → the same person has 2 accounts
```

Two problems follow: the same person signs up twice, and the login fails when they type their email with different capitals than at sign-up.

**How (two options).**

Option A, recommended: a unique index on the lower-case version of the email.

```sql
-- Remove the plain UNIQUE constraint, then:
CREATE UNIQUE INDEX app_user_email_lower_uk ON app_user (lower(email));
```

Also, in the application, save the email in lower case (`email.trim().toLowerCase()`) before inserting it. That way what you store is clean too.

Option B: the `citext` type ("case-insensitive text"), a PostgreSQL extension.
It's simpler to use, but it adds an extension to install, so we keep option A.

- **Risk:** if two rows already differ only by capitals, creating the index fails. You must clean them first.
- **Rollback:** `DROP INDEX app_user_email_lower_uk;` and put the plain `UNIQUE` back.

**What you learn.**
- A database compares text **exactly**. "The same for a human" ≠ "the same for the database".
- An index can be built on an *expression* (`lower(email)`), not only on a column.
- Defense in depth: the app normalises the data **and** the database guarantees the rule. If one of them forgets, the other still protects you.
- To go further: "PostgreSQL expression index", "data normalization".

---

### Decisions approved by Lyn (15 Dec 2026) ✅

| Idea | Decision | Why |
| --- | --- | --- |
| Log in with email (so `username` stays non-unique, used as a display name) | yes | Email is already unique. |
| Add `created_at` | not now | No user story needs it in V0. |
| Add a role column | not now | In V0, every user is an admin (US-01). |

---

## Table 2 — `COMPANY`

Current design:

| Column | Type | Note |
| --- | --- | --- |
| `id` | bigint | primary key |
| `name` | string | |
| `address` | string | |
| `admin_id` | bigint | foreign key → `USER.id` |

### Change 3 — `admin_id NOT NULL` ✅

**What.** Make `admin_id` mandatory.

**Why.** `Database.md` says: "Une entreprise a exactement un administrateur". But a foreign key alone accepts `NULL`.
A *foreign key* is a rule that says "this value must exist in another table". It only checks values that are filled in, so a company with no admin is still accepted.
`NOT NULL` is what turns "at most one admin" into "exactly one admin".

**How.**

```sql
admin_id BIGINT NOT NULL REFERENCES app_user(id)
```

- **Risk:** none if every existing company has an admin.
- **Rollback:** `ALTER TABLE company ALTER COLUMN admin_id DROP NOT NULL;`

**What you learn.**
- A foreign key checks that the value *exists*. `NOT NULL` checks that it is *there*. You often need both.
- "Exactly one" = foreign key + `NOT NULL`. "Zero or one" = foreign key alone.

---

### Change 4 — Say what happens when the admin is deleted (`ON DELETE RESTRICT`) ✅

**What.** Write the rule explicitly on the foreign key: you can't delete a user who still administers a company.

**Why.** When the row a foreign key points to is deleted, PostgreSQL needs to know what to do with the rows that point to it:
- `RESTRICT` / `NO ACTION` (default): refuse the delete.
- `CASCADE`: delete them too. Here that would delete the company, its zones, equipment, sensors… a big loss from a single click.
- `SET NULL`: empty the column. Impossible here, because of `NOT NULL`.

The default already refuses. Writing it out makes the choice visible to whoever reads the schema.

**How.**

```sql
admin_id BIGINT NOT NULL REFERENCES app_user(id) ON DELETE RESTRICT
```

- **Risk:** none (same behavior as the default).
- **Rollback:** recreate the foreign key without the clause.

**What you learn.**
- Every foreign key has an `ON DELETE` behavior, even when you don't write one.
- `CASCADE` is handy but dangerous: use it only when the child row means nothing without its parent.

---

### Change 5 — Index on `admin_id` ✅

**What.** Create an index on `company.admin_id`.

**Why.** An *index* is like the index at the back of a book: it lets the database find rows without reading the whole table.
PostgreSQL creates one automatically for the primary key and for `UNIQUE` columns, **but not for foreign keys**.
The query "list my companies" (`WHERE admin_id = ?`) runs on every login.

**How.**

```sql
CREATE INDEX company_admin_id_idx ON company (admin_id);
```

- **Risk:** none (an index takes a bit of disk space and slows writes very slightly).
- **Rollback:** `DROP INDEX company_admin_id_idx;`

**What you learn.**
- PostgreSQL does not index foreign keys for you. This is a classic beginner trap.
- Rule of thumb: index the columns you filter on (`WHERE`) and join on (`JOIN`).
- To go further: `EXPLAIN ANALYZE` shows whether a query uses an index.

---

### Documentation fix — "une à plusieurs zones" vs "0..*" ✅

The text of `Database.md` says "Une entreprise possède **une à plusieurs** zones". The diagram says `1 to 0..*` (zero or more).
The diagram is the right one: at US-01 the company is created **before** its zones (US-02), so it has zero zones at first.
Proposal: change the text to "zéro à plusieurs zones". This is a documentation change, not a schema change.

---

### Decisions approved by Lyn (15 Dec 2026) ✅

| Idea | Decision | Why |
| --- | --- | --- |
| A name can't appear twice for the same admin: `UNIQUE (admin_id, name)` | yes | Avoids two "Usine Nord" in the same list. Two different admins can still use the same name. |
| `address` optional (nullable) | yes | No user story uses the address. |

### Decision — One admin per company, in every version ✅

Lyn's decision (15 Dec 2026): a company has **exactly one admin**, in V0 and in every later version.
So `COMPANY.admin_id` (one column) stays the right model. We don't need a link table (`company_admin`), which would only be useful for several admins per company.

**What you learn.** The shape of a relation follows a business rule. "One per company" is a column. "Several per company" is a link table. Writing the decision down stops someone from adding complexity "just in case" later.

### Check — Company identified by `id`, admin linked by `id` (1 to many) ✅ already in the design

Lyn's request (15 Dec 2026): give the company an id, link the admin through that id so the name can be changed, with a 1-to-many relation.
**This is already what `Database.md` does**, so there's nothing to change:

```
USER (id) 1 ────< 0..* COMPANY (id, admin_id → USER.id, name)
```

- `COMPANY.id` is the primary key: a number that never changes.
- `COMPANY.admin_id` stores the **admin's id**, not their name or email.
- The other tables (`LOCATION_NODE.company_id`…) point to `COMPANY.id`, not to the name.
- So the admin can rename the company (`UPDATE company SET name = 'Usine Sud' WHERE id = 1;`) and nothing breaks: no link uses the name.
- One user → many companies; one company → exactly one admin.

**What you learn.** This is the *surrogate key* idea: an id with no business meaning that never changes. You link tables by this id. You never link them by a value people can edit (a name, an email), so renaming doesn't break anything.

---

## Table 3 — `LOCATION_NODE` (zones and stations)

Current design:

| Column | Type | Note |
| --- | --- | --- |
| `id` | bigint | primary key |
| `company_id` | bigint | foreign key → `COMPANY.id` |
| `parent_id` | bigint | foreign key → `LOCATION_NODE.id`; null for a zone, the parent zone for a station |
| `node_type` | string | `zone` or `station` |
| `name` | string | |
| `mission` | string | nullable text (US-04) |

Rules written in `Database.md` (Contraintes section):
- (a) `node_type` is `zone` or `station`;
- (b) a zone has `parent_id` null;
- (c) a station has a zone as its parent, **in the same company**;
- (d) a station has no children.

The rules are good. What's missing is the SQL that **enforces** them: for now they're only text.

### Design note — One table for two things (zone + station): keep it ✅

This design is called a *self-referencing table*: `parent_id` points to the same table.
The alternative is two tables, `zone` and `station` (with `station.zone_id NOT NULL`). That makes rules (b), (c) and (d) automatic,
but then `EQUIPMENT`, `SENSOR`, `NODE_REQUIREMENT`, `ENERGY_OBJECTIVE`, `ENERGY_BASELINE` and `EVENT` would each need **two** columns (`zone_id` / `station_id`).
Keeping one table is the better trade-off: one link everywhere, and the rules are enforced with the changes below.

### Change 6 — `CHECK` on `node_type` and `NOT NULL` columns ✅

**What.** Only allow `zone` or `station`, and make `company_id`, `node_type` and `name` mandatory.

**Why.** A `CHECK` is a rule that the database checks on **every** insert or update. Without it, a typo like `'Zone'` or `'staton'` gets in silently, and every query that filters on `'zone'` stops finding that row.

**How.**

```sql
company_id BIGINT NOT NULL REFERENCES company(id) ON DELETE RESTRICT,
node_type  TEXT   NOT NULL CHECK (node_type IN ('zone', 'station')),
name       TEXT   NOT NULL,
```

- **Risk:** none on a new table.
- **Rollback:** `ALTER TABLE location_node DROP CONSTRAINT <constraint_name>;`

**What you learn.** A `CHECK` turns a sentence in the documentation into a rule that can't be broken.

### Change 7 — Zone without a parent, station with a parent (rules b) ✅

**How.** A `CHECK` that ties the two columns together:

```sql
CONSTRAINT location_node_parent_by_type_ck CHECK (
     (node_type = 'zone'    AND parent_id IS NULL)
  OR (node_type = 'station' AND parent_id IS NOT NULL)
)
```

**What you learn.** A `CHECK` can compare several columns **of the same row**.

### Change 8 — The parent is a zone of the same company (rules c and d) ✅

**Why.** A `CHECK` only sees **its own row**. It can't read the parent row to check that it's a zone of the same company.
Without this rule, nothing stops station 12 of company A from being attached to a zone of company B. That's a data leak between companies.

**How (composite foreign key).** We make the foreign key compare three columns instead of one:

```sql
-- 1. The (id, company_id, node_type) triple becomes something a foreign key can point to.
ALTER TABLE location_node
  ADD CONSTRAINT location_node_id_company_type_uk UNIQUE (id, company_id, node_type);

-- 2. A computed column: 'zone' when there is a parent, NULL otherwise.
ALTER TABLE location_node
  ADD COLUMN parent_type TEXT
  GENERATED ALWAYS AS (CASE WHEN parent_id IS NULL THEN NULL ELSE 'zone' END) STORED;

-- 3. The parent must have the same company AND be of type 'zone'.
ALTER TABLE location_node
  ADD CONSTRAINT location_node_parent_fk
  FOREIGN KEY (parent_id, company_id, parent_type)
  REFERENCES location_node (id, company_id, node_type)
  ON DELETE RESTRICT;
```

Result: the parent is necessarily a zone (rule c), of the same company (rule c), and since a parent is always a zone, a station can never be a parent (rule d).
For a zone, `parent_id` is NULL, so PostgreSQL skips the foreign key check (default behavior `MATCH SIMPLE`).

- **Alternative:** a *trigger* (a function that runs before every insert). It's more flexible, but it's code to maintain and test, and it's less visible. The composite key is pure declarative SQL.
- **Risk:** existing data that breaks the rule would block the change. It has to be fixed first.
- **Rollback:** `DROP CONSTRAINT location_node_parent_fk`, then drop the column and the `UNIQUE`.

**What you learn.**
- A foreign key can span **several columns** to check several things at once.
- *Generated column*: a value computed automatically by the database.
- Prefer a declarative rule (constraint) to code (trigger) whenever possible.

### Change 9 — Indexes on `company_id` and `parent_id` ✅

```sql
CREATE INDEX location_node_company_id_idx ON location_node (company_id);
CREATE INDEX location_node_parent_id_idx  ON location_node (parent_id);
```

**Why.** "The zones of my company" and "the stations of this zone" are the most frequent queries in the 3D interface. Same lesson as change 5: foreign keys aren't indexed automatically.

### Decisions approved by Lyn (15 Dec 2026) ✅

| Idea | Decision | Why |
| --- | --- | --- |
| Deleting a zone that has stations | refuse (`RESTRICT`) | Avoids losing a whole zone and its stations, equipment and sensors with one click. |
| Unique name among siblings: `UNIQUE NULLS NOT DISTINCT (company_id, parent_id, name)` | yes | Avoids two "Station 1" in the same zone. `NULLS NOT DISTINCT` (PostgreSQL 15+) is needed so the rule also applies to zones, whose `parent_id` is NULL. |
| `mission` stays nullable free text | yes | Matches US-04 and `Database.md`: the requirements, not the mission, carry the numbers. |

---

## Table 4 — `NODE_REQUIREMENT` (operational requirements)

Current design:

| Column | Type | Note |
| --- | --- | --- |
| `id` | bigint | primary key |
| `location_node_id` | bigint | foreign key → `LOCATION_NODE.id` |
| `metric` | string | `temperature`, `puissance_electrique`, `debit`, `pression`, `occupation`, `vibration` |
| `operator` | string | `>=`, `<=`, `>`, `<`, `=` |
| `target_value` | decimal | |
| `unit` | string | free text |
| `enabled` | boolean | |

Example: "débit `>=` 80 m³/h" on a pump station (US-05). It's checked in US-27 (monitoring) and US-37 (an action must not make it false).

### Change 10 — `CHECK`, `NOT NULL`, `enabled` true by default, index ✅

```sql
location_node_id BIGINT  NOT NULL REFERENCES location_node(id),
operator         TEXT    NOT NULL CHECK (operator IN ('>=', '<=', '>', '<')),
target_value     NUMERIC NOT NULL,
enabled          BOOLEAN NOT NULL DEFAULT true,
-- + index, same lesson as change 5:
CREATE INDEX node_requirement_location_node_id_idx ON node_requirement (location_node_id);
```

**Why `NUMERIC` and not `FLOAT`.** `NUMERIC` stores the exact value you type (80.1 stays 80.1). `FLOAT` is approximate (80.1 can become 80.09999…). For a target typed in by a human, we want exactness.

### Change 11 — One reference table for quantities and their units ✅ (new table, approved)

**Problem.** `unit` is free text, independent of `metric`. Nothing stops `debit >= 80 kW` (a flow measured in kilowatts?) or `°C` vs `C` vs `celsius`.
The **same list** of quantities is also copied in `SENSOR.measured_quantity`. If you add `humidite` in one place, you have to remember the other.

**What.** A small reference table with one row per quantity:

```sql
CREATE TABLE measured_quantity (
  code TEXT PRIMARY KEY,   -- 'debit', 'temperature', ...
  unit TEXT NOT NULL       -- 'm3/h', '°C', ...
);
INSERT INTO measured_quantity VALUES
  ('temperature', '°C'), ('puissance_electrique', 'kW'), ('debit', 'm3/h'),
  ('pression', 'bar'), ('occupation', 'personnes'), ('vibration', 'mm/s');
```

Then `NODE_REQUIREMENT.metric` and `SENSOR.measured_quantity` become foreign keys to `measured_quantity(code)`, and the `unit` column disappears from `NODE_REQUIREMENT`: the unit comes from the quantity.

- **Pros:** one list instead of two, impossible to have an inconsistent unit, adding a quantity = one `INSERT`.
- **Alternative:** keep the column with a `CHECK` on each (metric, unit) pair. No new table, but the list stays copied in two places.
- **Risk:** a new table plus 2 columns changed. Small on a schema that isn't in production yet.

**What you learn.** *Normalization*: a piece of information (here, "the unit of a flow is m³/h") should live in **one place only**. A *reference table* (or *lookup table*) is the usual tool for that.

#### Extension (Lyn's question) — One reference table for **all** the units in the system

Lyn's question: "there's another table with units, can we have a single reference table for all the units?" **Yes**, and it's even better.

Where units appear today:

| Table | Column | Possible units |
| --- | --- | --- |
| `NODE_REQUIREMENT` | `unit` (free text) | depends on `metric` |
| `ENERGY_OBJECTIVE` | `unit` | `kWh` or `kW`, depends on `indicator` |
| `ENERGY_BASELINE` | `unit` | `kWh` or `kW`, depends on `indicator` |
| `SENSOR` | (none) | implied by `measured_quantity` |
| `SENSOR_THRESHOLD` | (none) | implied by the sensor's quantity |
| `EQUIPMENT.operating_parameters` | (JSON) | implied (`debit_nominal`, `puissance`) |

**Important point:** the table should list **quantities with their unit**, not units alone.
A table with just `kW`, `m3/h`, `°C` wouldn't stop "flow in kW". What makes things consistent is the **quantity → unit** link.

```sql
CREATE TABLE measured_quantity (
  code     TEXT PRIMARY KEY,
  unit     TEXT NOT NULL,
  category TEXT NOT NULL CHECK (category IN ('mesure', 'indicateur_energie'))
);
INSERT INTO measured_quantity (code, unit, category) VALUES
  ('temperature',          '°C',        'mesure'),
  ('puissance_electrique', 'kW',        'mesure'),
  ('debit',                'm3/h',      'mesure'),
  ('pression',             'bar',       'mesure'),
  ('occupation',           'personnes', 'mesure'),
  ('vibration',            'mm/s',      'mesure'),
  ('energie',              'kWh',       'indicateur_energie'),
  ('puissance_moyenne',    'kW',        'indicateur_energie');
```

Then:
- `NODE_REQUIREMENT.metric` and `SENSOR.measured_quantity` → foreign key to a quantity of category `mesure`;
- `ENERGY_OBJECTIVE.indicator` and `ENERGY_BASELINE.indicator` → foreign key to a quantity of category `indicateur_energie`;
- **the 3 `unit` columns disappear**: the unit is read from `measured_quantity`;
- thresholds and the JSON parameters use the unit of their quantity.

The `category` check is done with the same technique as change 8: a composite foreign key `(code, category)`.

**What you learn.** One fact ("the flow is in m³/h") stored in one place. If tomorrow you switch to L/min, you change **one** row, not 3 columns spread across thousands of rows.

### Change 12 — Remove the `=` operator ✅

**Why.** A sensor measures continuous values: 79.98, 80.03, 80.01… A requirement "`debit = 80`" would be false almost all the time, so it would trigger mission anomalies for nothing.
The useful cases are covered by the other operators: "an empty zone" (occupation `= 0`) is written `occupation <= 0`.
Same reasoning for `SENSOR_THRESHOLD.operator` (table 8).

**What you learn.** You never compare measured decimal numbers with `=`: you use a range or a tolerance.

### Change 13 — `aggregation` column (sum, avg, min, max) ✅

`Database.md` says: "La valeur observée est calculée par l'application… Le diagramme ne décrit pas la formule."
But the formula changes the answer. Example: a station with 3 pumps, each at 30 m³/h, and the requirement `debit >= 80`:
- **sum**: 90 ≥ 80 → met. Turning off one pump → 60 → **refused** (US-37).
- **min**: 30 ≥ 80 → not met.
- **average**: 30 → not met.

For the solver (US-37, US-38) to be able to check an action, it has to know which rule applies.
**Proposal:** an `aggregation` column (`sum` | `avg` | `min` | `max`), `NOT NULL`, chosen by the admin for each requirement.

### Change 14 — Deleting a node deletes its requirements (`ON DELETE CASCADE`) ✅

A requirement means nothing without its zone or station. Here `CASCADE` makes sense (unlike `COMPANY → USER`, change 4): deleting a station also deletes its requirements.
The decision "refuse to delete a zone that has stations" (table 3) still applies.

### Decisions approved by Lyn (15 Dec 2026) ✅

Changes 10 to 14 approved, including the `measured_quantity` reference table for **all** the units in the system, and the `occupation` unit = `personnes`.
Note: with change 11, the `unit` column of `NODE_REQUIREMENT` disappears (the unit comes from `measured_quantity`).

---

## Table 5 — `ENERGY_OBJECTIVE` (energy target, ISO 50001)

Current design:

| Column | Type | Note |
| --- | --- | --- |
| `id` | bigint | primary key |
| `location_node_id` | bigint | foreign key → `LOCATION_NODE.id` (exactly one of the two) |
| `equipment_id` | bigint | foreign key → `EQUIPMENT.id` (exactly one of the two) |
| `indicator` | string | `energie` or `puissance_moyenne` |
| `operator` | string | `>=`, `<=`, `>`, `<`, `=` |
| `target_value` | decimal | |
| `unit` | string | `kWh` or `kW` → **removed by change 11** |
| `valid_from` | datetime | |
| `valid_until` | datetime | null = target still open |

Example: "station P1: energy ≤ 500 kWh" (US-14). Compared with the actual consumption in US-15.

### Change 15 — "Exactly one of the two" with `num_nonnulls` ✅

```sql
CONSTRAINT energy_objective_one_scope_ck
  CHECK (num_nonnulls(location_node_id, equipment_id) = 1)
```

`num_nonnulls(...)` counts the values that are filled in. `= 1` means "exactly one".
It's equivalent to `(a IS NULL) <> (b IS NULL)` from `Database.md`, but easier to read, and it still works if a third possible scope is added one day.
Plus: an index on each of the two foreign keys, and `indicator` → foreign key to `measured_quantity` (category `indicateur_energie`, change 11).

### Change 16 — Dates: `TIMESTAMPTZ` and `valid_until > valid_from` ✅

```sql
valid_from  TIMESTAMPTZ NOT NULL,
valid_until TIMESTAMPTZ,
CONSTRAINT energy_objective_period_ck
  CHECK (valid_until IS NULL OR valid_until > valid_from)
```

**Why `TIMESTAMPTZ`.** `TIMESTAMP` stores "15/12 at 18:00" without saying in which time zone. `TIMESTAMPTZ` stores an exact instant.
With summer/winter time changes, or an Arduino set to UTC, plain `TIMESTAMP` gives a one-hour offset in the consumption calculations.
This rule will apply to **all** the dates in the schema (sensors, events, actions).

### Change 17 — Remove `operator` (always "≤") ✅

**Why.** An ISO 50001 target (§3.4.15) is an **improvement**: consume **less**. "energy ≥ 500 kWh" would mean "consume at least 500 kWh", which has no meaning for a target.
Keeping a column that only ever has one valid value invites mistakes. Rule: **actual consumption ≤ `target_value`**, written once in the app.

### Change 18 — Add a `period` (per day, week, month, year) ✅

**Problem.** "energy ≤ 500 kWh"… but over **what duration**? If the target is open (`valid_until` null), the energy accumulates forever and the target ends up always exceeded.
The validity dates (`valid_from` / `valid_until`) say **when** the target applies, not **over what window** consumption is measured.

```sql
period TEXT NOT NULL CHECK (period IN ('jour', 'semaine', 'mois', 'an'))
```

Example: "≤ 500 kWh **per day**, from 01/01/2027, no end date".
For `puissance_moyenne`, the period is the window the average is computed over.
`ENERGY_BASELINE` (table 10) will need the same notion so the two can be compared (US-15).

### Change 19 — No two targets overlapping on the same scope ✅

**Problem.** Two targets "station P1, energy" from 01/01 to 31/12 and from 01/06 with no end: in June, which one do we compare against?

```sql
-- btree_gist ships with PostgreSQL (official "contrib" module), nothing to download,
-- but it's an extension to enable → to approve, like any dependency.
CREATE EXTENSION IF NOT EXISTS btree_gist;

ALTER TABLE energy_objective ADD CONSTRAINT energy_objective_no_overlap
  EXCLUDE USING gist (
    location_node_id WITH =,
    equipment_id     WITH =,
    indicator        WITH =,
    period           WITH =,   -- a daily target and a monthly target can coexist
    tstzrange(valid_from, valid_until) WITH &&   -- && = "the periods overlap"
  );
```

**Several targets for the same station: yes** (Lyn's question).
Only targets that are **the same on every point** are blocked: same node or equipment + same `indicator` + same `period` + overlapping dates. Example for station P1:

| indicator | period | target | validity | allowed? |
| --- | --- | --- | --- | --- |
| energie | jour | ≤ 500 kWh | 2027 → open | ✅ |
| energie | mois | ≤ 14 000 kWh | 2027 → open | ✅ (different period) |
| puissance_moyenne | jour | ≤ 25 kW | 2027 → open | ✅ (different indicator) |
| energie | jour | ≤ 450 kWh | 01/06/2027 → open | ❌ overlaps the first row |

To change a target over time: close the old one (`valid_until = 31/05/2027`) and create the new one from 01/06/2027. The history is kept.

An *exclusion constraint* is a generalized `UNIQUE`: instead of "no two equal rows", it means "no two rows that overlap".
`tstzrange(start, NULL)` represents an open period ("from start onwards").
- **Alternative:** check it in the app before saving. Simpler, but two simultaneous requests can both get through.

### Decisions approved by Lyn (15 Dec 2026) ✅

Changes 15 to 19 approved, including the `btree_gist` extension.

| Idea | Decision | Why |
| --- | --- | --- |
| Deleting a node or a piece of equipment deletes its targets (`CASCADE`) | yes | Same logic as the requirements (change 14). |
| Target as an absolute value (500 kWh), not as "−10 % vs the baseline" | yes for now | Simpler. The percentage can be computed for display (US-15) without storing it. |
| `period` in the demo | `jour` | Short enough to see results during a demo. |

### Later improvement — Intensity EnPI (kWh per m³) 💡 (not now)

Today the indicators are simple consumption values (`energie`, `puissance_moyenne`).
ISO 50001 also recommends **normalized** indicators (EnPI, §3.4.4), for example **kWh per m³ pumped**: if the station pumps twice as much, it's normal for it to consume more.
This could be added later as a new row in `measured_quantity` (category `indicateur_energie`, unit `kWh/m3`), computed from the `puissance_electrique` and `debit` sensors. The schema would barely change.

---

## Table 6 — `EQUIPMENT`

Current design:

| Column | Type | Note |
| --- | --- | --- |
| `id` | bigint | primary key |
| `location_node_id` | bigint | foreign key → `LOCATION_NODE.id` (zone or station) |
| `name` | string | |
| `service` | string | pump, motor, server… (free text) |
| `operating_parameters` | json | e.g. `{ "debit_nominal": 80, "puissance": 15 }` |

US-06 ("ajouter et configurer des équipements"). Used by the agent (machines of the node), the solver (which machine to turn off, estimated savings US-39) and US-16 (the machines that consume the most).

### Change 20 — `NOT NULL`, index, `JSONB` instead of `JSON` ✅

```sql
location_node_id     BIGINT NOT NULL REFERENCES location_node(id) ON DELETE RESTRICT,
name                 TEXT   NOT NULL,
operating_parameters JSONB  NOT NULL DEFAULT '{}'
  CHECK (jsonb_typeof(operating_parameters) = 'object'),
CREATE INDEX equipment_location_node_id_idx ON equipment (location_node_id);
```

**`JSON` vs `JSONB`.**
- `JSON` stores the text as is: it's re-read on every query, and duplicate keys are kept.
- `JSONB` ("JSON Binary") stores a parsed version: faster to read, can be indexed, and supports operators like `->>` (read a key) and `?` (does the key exist?).
- Rule: always `JSONB` in PostgreSQL unless there's a specific reason. This also applies to `SENSOR_HISTORY`, `ACTUATOR`, `EVENT_SENSOR_VALUE`, `ENERGY_BASELINE`.

`jsonb_typeof(...) = 'object'` forbids storing `42` or `[1,2]` where we expect `{ ... }`.

### Change 21 — Fixed list for `service` (`CHECK`, no new table) ✅ (reference-table version rejected by Lyn)

**Problem.** In free text, "pompe", "Pompe", "pump" and "pompe " are 4 different types. US-16 ("which equipment consumes the most", grouped by type) would give wrong totals.

```sql
CREATE TABLE equipment_service (
  code TEXT PRIMARY KEY          -- 'pompe', 'moteur', 'serveur', 'lampe'
);
-- equipment.service → REFERENCES equipment_service(code)
```

Adding a new machine type = one `INSERT`, with no schema change. This matches `Database.md`: "aucune table ne dépend d'un type de machine".
- **Alternative:** a `CHECK (service IN (...))`. No new table, but you have to change the schema for every new type.

### Change 22 — Keys of `operating_parameters` = quantity codes ✅

**Problem.** `{ "debit_nominal": 80, "puissance": 15 }`: in what units? 15 kW or 15 W? And `puissance` doesn't match any code in `measured_quantity` (`puissance_electrique`).

**Proposal.** Each key is a quantity code (change 11), and the value is in that quantity's unit:

```json
{ "puissance_electrique": 15, "debit": 80 }
```

→ 15 **kW** and 80 **m³/h**, read from `measured_quantity`. The agent and the solver compare these nominal values directly with the sensors of the same quantity.
`puissance_electrique` becomes **mandatory**, because the solver needs it to estimate savings (US-39) and US-16 to rank machines:

```sql
CHECK (operating_parameters ? 'puissance_electrique')
```

- **Alternative:** a table `equipment_parameter (equipment_id, quantity_code, nominal_value)`. Stricter (a foreign key on each key, numeric values guaranteed), but heavier to read and write. JSONB is enough here.

**What you learn.** JSON brings flexibility, but **you** have to set the rules (key names, units, required keys), because the database doesn't know them.

### Decisions approved by Lyn (15 Dec 2026) ✅

| Idea | Decision | Why |
| --- | --- | --- |
| Unique name per node: `UNIQUE (location_node_id, name)` | yes | Avoids two "Pompe 1" in the same station. |
| Deleting a node that still has equipment | refuse (`RESTRICT`) | A piece of equipment carries sensors and history. Losing it with one click is too risky. |
| `status` column (running, stopped, broken) | no | The current state (US-25) is derived from the sensors and the last executed command. Storing it would create a second "truth" that can become wrong. |

### Decisions approved by Lyn (15 Dec 2026) ✅

- **`JSONB`** instead of `JSON` (change 20), for every JSON column in the schema.
- **`service` = a selectable list, without a new table** (change 21, `CHECK` version):

```sql
service TEXT NOT NULL CHECK (service IN ('pompe', 'moteur', 'serveur', 'lampe'))
```

  In the Angular interface, the form shows a dropdown with these values. The `CHECK` guarantees that nothing else gets in, even through the API.
  *Why `CHECK` rather than `CREATE TYPE ... AS ENUM`:* both work, but a `CHECK` is easier to change (just replace the constraint), whereas you can never remove a value from an `ENUM`.
  Trade-off accepted: adding a new type = a small schema change (to approve, section 4 of CLAUDE.md).
- **Unique name per station:** `UNIQUE (location_node_id, name)`.
- **Refuse to delete a node that still has equipment:** `ON DELETE RESTRICT`.

- **`service` list:** `pompe`, `moteur`, `serveur`, `lampe`.
- **Change 22 approved:** JSON keys = quantity codes, `puissance_electrique` required.
- **No `status` column:** the state (US-25) is derived from the sensors and the last command.

---

## Table 7 — `SENSOR`

Current design:

| Column | Type | Note |
| --- | --- | --- |
| `id` | bigint | primary key |
| `location_node_id` | bigint | foreign key → `LOCATION_NODE.id` (exactly one of the two) |
| `equipment_id` | bigint | foreign key → `EQUIPMENT.id` (exactly one of the two) |
| `measured_quantity` | string | → foreign key to `measured_quantity` (change 11) |
| `behavior` | string | `periodique`, `evenementiel`, `interrogation`, `degrade` |

US-07 (add and configure sensors), US-21 (simulate a sensor malfunction), US-24 (real time), US-31 (sensor anomalies).

### Change 23 — Same base rules as the other tables ✅

```sql
CONSTRAINT sensor_one_scope_ck CHECK (num_nonnulls(location_node_id, equipment_id) = 1),
CREATE INDEX sensor_location_node_id_idx ON sensor (location_node_id);
CREATE INDEX sensor_equipment_id_idx     ON sensor (equipment_id);
```

Same lesson as change 15. `measured_quantity` already points to `measured_quantity` (category `mesure`), approved in change 11.

### Change 24 — A `name` and an `external_id` ✅

**Problem 1.** A sensor has no name. In the interface (US-24, 3D view) you'll see "sensor 17" instead of "Débitmètre P1".
**Problem 2.** When an Arduino (or the simulator) sends a value over MQTT or serial, how do you know **which row** it's for? The `id` is generated by the database, so the device doesn't know it.

```sql
name        TEXT NOT NULL,
external_id TEXT NOT NULL UNIQUE   -- e.g. 'ns4e/p1/debit-1' (MQTT topic) or the card's id
```

**What you learn.** The internal `id` (surrogate key) is used for links between tables. The `external_id` (*natural key*) is the name the outside world uses. You need both.

### Change 25 — Split `behavior` into two columns ✅

**Problem.** `behavior` mixes two different questions:
- **How** the sensor sends its data: `periodique` (every N seconds), `evenementiel` (when something changes), `interrogation` (when the app asks it);
- **Whether** it is working: `degrade`.

A sensor can be **periodic AND degraded** at the same time. With a single column, you lose the information about its mode when you mark it degraded, and you have to find the mode again to repair it.

```sql
behavior TEXT    NOT NULL CHECK (behavior IN ('periodique', 'evenementiel', 'interrogation')),
degraded BOOLEAN NOT NULL DEFAULT false   -- set by the simulator (US-21), read by the agent (US-31)
```

**What you learn.** One column = one question. If a column holds values that answer two different questions, it should be split.

### Change 26 — Sampling interval for periodic sensors ✅

**Problem.** "periodic"… every 1 second or every hour? The simulator (US-19) and the detection of a *missing* measurement (US-31: no data for too long) both need this value.

```sql
sampling_interval_s INTEGER CHECK (sampling_interval_s > 0),
CONSTRAINT sensor_interval_if_periodic_ck CHECK (
  (behavior = 'periodique') = (sampling_interval_s IS NOT NULL)
)
```

Required if periodic, forbidden otherwise (same idea as change 7).

### Decisions approved by Lyn (15 Dec 2026) ✅

Changes 23 to 26 approved.

| Idea | Decision | Why |
| --- | --- | --- |
| Deleting a sensor that has history, or a piece of equipment that has sensors | refuse (`RESTRICT`) | The history is used to compute the baseline (ENERGY_BASELINE) and to explain past events. |

---

## Table 8 — `SENSOR_THRESHOLD`

Current design:

| Column | Type | Note |
| --- | --- | --- |
| `id` | bigint | primary key |
| `sensor_id` | bigint | foreign key → `SENSOR.id` |
| `operator` | string | `>=`, `<=`, `>`, `<`, `=` → **`=` removed** (change 12) |
| `threshold_value` | decimal | in the unit of the sensor's quantity |
| `severity` | string | `info`, `warning`, `critical` |

US-08 (define thresholds), US-28 (alert when a threshold is crossed).
Reminder from `Database.md`: the **threshold** raises the alert, the **requirement** (table 4) judges the mission. They can use the same number, each in its own role.

### Change 27 — Base rules ✅

```sql
sensor_id       BIGINT  NOT NULL REFERENCES sensor(id) ON DELETE CASCADE,
operator        TEXT    NOT NULL CHECK (operator IN ('>=', '<=', '>', '<')),
threshold_value NUMERIC NOT NULL,
severity        TEXT    NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
CREATE INDEX sensor_threshold_sensor_id_idx ON sensor_threshold (sensor_id);
```

`CASCADE` here: a threshold is a setting of its sensor and means nothing without it. (Deleting a sensor that has history is already refused, table 7.)

### Change 28 — No two identical thresholds: `UNIQUE (sensor_id, severity, operator)` ✅

**Problem.** Two "warning, >" thresholds on the same sensor (80 and 90): which one applies? Two alerts for the same thing?
The rule still allows a **high** threshold and a **low** threshold of the same severity:

| severity | operator | value | allowed? |
| --- | --- | --- | --- |
| warning | > | 90 | ✅ |
| warning | < | 10 | ✅ (low threshold) |
| critical | > | 110 | ✅ |
| warning | > | 95 | ❌ second "warning >" |

**App rule (not in the DB):** a `critical` should be "further away" than the `warning` (critical > 110 and warning > 90, not the other way around). The Angular form and the API check it, because a `CHECK` can't compare two different rows.

### Change 29 — An `enabled` column ✅

```sql
enabled BOOLEAN NOT NULL DEFAULT true
```

Lets you silence a threshold (for example during maintenance) without deleting it and having to recreate it. Same idea as `NODE_REQUIREMENT.enabled`, for consistency.

### Later improvement — Avoid repeated alerts (hysteresis) 💡 (not now)

If the flow wobbles around 90 (89.9, 90.1, 89.8, 90.2…), a "> 90" threshold raises an alert on every crossing.
The usual fix is *hysteresis*: the alert triggers above 90 and only clears below 88. Or a minimum duration ("above 90 for 30 s").
This could be added later as a column (`hysteresis` or `min_duration_s`). For a first demo, it's not needed.

### Decisions approved by Lyn (15 Dec 2026) ✅

Changes 27 to 29 approved. Hysteresis stays a later improvement.

---

## Table 9 — `ACTUATOR`

Current design:

| Column | Type | Note |
| --- | --- | --- |
| `id` | bigint | primary key |
| `equipment_id` | bigint | foreign key → `EQUIPMENT.id` |
| `configuration` | json | `{ "command": "ON", "payload": {}, "form": "" }` |

US-09 (configure the actuators). It's the solver's "toolbox": the actions it can propose (US-36) and execute (US-42), recorded in `SYSTEM_BEHAVIOR`.

### Change 30 — Base rules + `JSONB` ✅

```sql
equipment_id  BIGINT NOT NULL REFERENCES equipment(id) ON DELETE RESTRICT,
configuration JSONB  NOT NULL CHECK (jsonb_typeof(configuration) = 'object'),
CREATE INDEX actuator_equipment_id_idx ON actuator (equipment_id);
```

### Change 31 — A `name` and an `external_id` ✅

Same reason as sensors (change 24), in the other direction: here it's the **app that sends** an order to the Arduino. It needs an address (MQTT topic, pin, card id).

```sql
name        TEXT NOT NULL,          -- e.g. 'Relais pompe 1'
external_id TEXT NOT NULL UNIQUE    -- e.g. 'ns4e/p1/pompe-1/cmd'
```

### Change 32 — Several commands per actuator ✅

**Problem.** The current JSON holds **one** command (`"command": "ON"`). But `Database.md` says: "Éteindre est une commande présente dans `ACTUATOR.configuration`, par exemple `OFF`".
A relay needs at least `ON` **and** `OFF`, and a speed controller needs `SET_SPEED` with a value.

**Proposal:** a **list** of commands in the JSON:

```json
{
  "commands": [
    { "command": "ON",  "form": "button" },
    { "command": "OFF", "form": "button" },
    { "command": "SET_SPEED", "form": "slider",
      "payload": { "min": 0, "max": 100, "unit": "%" } }
  ]
}
```

```sql
CHECK (jsonb_typeof(configuration -> 'commands') = 'array')
```

- `command`: the name of the order (what `SYSTEM_BEHAVIOR.command` stores).
- `payload`: the description of the accepted parameter (allowed range); its actual value goes in `SYSTEM_BEHAVIOR.command_value`.
- `form`: the type of control shown in the interface: `button` or `slider` (confirmed).

**App rule (not in the DB):** `SYSTEM_BEHAVIOR.command` must be one of the commands in this list. The API checks it before saving.

- **Alternative:** an `actuator_command` table (one row per command). Stricter, but one more table, whereas the list is only ever read as a whole (sent to the agent, shown in the UI).

**What you learn.** When a JSON holds "one thing" but the business needs "several", go to an array: you anticipate the cardinality (how many items) right away, rather than breaking the format later.

### Decisions approved by Lyn (15 Dec 2026) ✅

| Idea | Decision | Why |
| --- | --- | --- |
| Deleting an actuator that has already executed commands | refuse (`RESTRICT`) | The action history (US-44) and the before/after evaluation (US-45) depend on it. |
| Estimated energy effect of each command (for US-39) | later | For `OFF`, the saving = the machine's nominal `puissance_electrique` (change 22). Enough for a start. |

**Lyn's clarification (15 Dec 2026):** the actuator is defined by the admin, like a sensor (US-09).
So the admin creates it in an Angular form: they give its `name`, its `external_id`, and fill in the list of its commands (`ON`, `OFF`, `SET_SPEED`…).
This matches changes 30 to 32: same structure as `SENSOR` (name + external address), and the command list is entered by the user rather than hard-coded.

### Decisions approved by Lyn (15 Dec 2026) ✅

Changes 30 to 32 approved: `name` + unique `external_id`, a list of commands in `configuration`, `form` = control type in the interface (`button` | `slider`).
Deleting an actuator that has already executed commands is refused (`RESTRICT`).

**Why `external_id`, in one sentence.** The `id` is created by the database, so the Arduino can't know it. The `external_id` (e.g. the MQTT topic `ns4e/p1/pompe-1/cmd`) is the address that the app and the device both know, so the app can send an order to the right actuator.

---

> **End of the setup tables (requirement 1).** Tables 1 to 9 all approved by Lyn (15 Dec 2026).

---

# Tables 10 to 15 — data produced by the system (later requirements)

Reviewed together at Lyn's request. Same common rules as before, without repeating them each time:
**all dates in `TIMESTAMPTZ`** (change 16), **all JSON in `JSONB`** (change 20), **`NOT NULL` + an index on every foreign key** (change 5), **"exactly one of the two" with `num_nonnulls(...) = 1`** (change 15).

---

## Table 10 — `ENERGY_BASELINE` (energy baseline, EnB ISO 50001 §3.4.7)

`id`, `location_node_id` / `equipment_id`, `indicator`, `reference_value`, `unit`, `period_start`, `period_end`, `reference_conditions` (json). US-13, US-15.

### Change 33 — Same rules as `ENERGY_OBJECTIVE` ✅
- `unit` removed, `indicator` → `measured_quantity` (category `indicateur_energie`), change 11.
- `CHECK (period_end > period_start)`. Here both dates are required: a baseline is computed over a **closed** past period.

### Change 34 — Add `period` (jour | semaine | mois | an) ✅

**Why.** For US-15 you compare the target "≤ 500 kWh **per day**" with the baseline. The baseline must therefore be expressed in the **same window**: "on average 540 kWh **per day** between January and March".
Without `period`, `reference_value` could be the total over the 3 months (48,600 kWh), and the comparison would be wrong. The rule: compare a target and a baseline only if `indicator` **and** `period` **and** the scope are the same.

### Change 35 — No two baselines overlapping for the same scope ✅

Same exclusion constraint as change 19 (`btree_gist` already approved), on `tstzrange(period_start, period_end)`.
When the mission or the equipment changes, the new baseline starts **after** the old one ends (`Database.md`: "les lignes précédentes restent"). The current baseline = the one with the most recent `period_end`.

---

## Table 11 — `SENSOR_HISTORY` (measurements)

`id`, `sensor_id`, `payload_value` (json), `measured_at`. US-23, US-24, US-26, used to compute the baseline.

### Change 36 — Composite index `(sensor_id, measured_at)` ✅

**Why.** This is the **biggest table** in the system: 10 sensors × 1 measurement per second = **864,000 rows per day**.
Almost every query is "the measurements of **this** sensor **between** two dates" (graphs US-26, baseline computation, agent).

```sql
CREATE INDEX sensor_history_sensor_time_idx ON sensor_history (sensor_id, measured_at);
```

**What you learn.** A *composite index* covers several columns, **in order**: like a phone book sorted by last name then first name. Here: first the sensor, then the time, which matches `WHERE sensor_id = ? AND measured_at BETWEEN ? AND ?` exactly.
This index replaces the plain index on `sensor_id` (the first column of the composite index is enough for that).

### Change 37 — A numeric `value` column, next to the raw JSON ✅

**Problem.** The number (e.g. 79.8 m³/h) is buried in the JSON. To compute the average or the sum over 3 months (baseline), PostgreSQL would have to open and convert millions of JSON documents, which is slow, and nothing guarantees it's a number.

```sql
value   NUMERIC,          -- the extracted measurement, in the unit of the sensor's quantity
payload JSONB NOT NULL    -- the raw message, kept as is
```

`value` is **null** if the message couldn't be read: that's an "incoherent measurement" signal for US-31.

### Later improvement 💡 (not now)
At this volume, you'd later look at *partitioning* (splitting the table by month), or the TimescaleDB extension made for time series. Not needed for a demo.

---

## Table 12 — `EVENT` (alerts and anomalies)

`id`, `equipment_id` (nullable), `location_node_id` (nullable), `event_type`, `anomaly_type`, `detected_at`. US-28, US-29 to US-35, US-48.

### Change 38 — Exactly one scope ✅
`Database.md`: "EVENT porte le nœud **ou** l'équipement" → `CHECK (num_nonnulls(location_node_id, equipment_id) = 1)`.

### Change 39 — Clarify `event_type` vs `anomaly_type` ✅

**Problem.** `event_type` is free text and its role isn't described. Proposal: an event is either a **threshold alert** (US-28, raised by `SENSOR_THRESHOLD`) or an **anomaly** (US-29 to US-32, detected by the agent).

```sql
event_type   TEXT NOT NULL CHECK (event_type IN ('alerte_seuil', 'anomalie')),
anomaly_type TEXT CHECK (anomaly_type IN ('energie', 'mission', 'equipement', 'capteur')),
threshold_id BIGINT REFERENCES sensor_threshold(id) ON DELETE SET NULL,
CONSTRAINT event_type_fields_ck CHECK (
     (event_type = 'alerte_seuil' AND anomaly_type IS NULL)
  OR (event_type = 'anomalie'     AND anomaly_type IS NOT NULL AND threshold_id IS NULL)
)
```

`threshold_id` says **which** threshold was crossed (and therefore its `severity`).

### Change 40 — Columns required by the user stories ✅

| Column | User story | Why |
| --- | --- | --- |
| `resolved_at TIMESTAMPTZ` (null = still open) | US-48 "savoir si une anomalie a été résolue" | Nothing in the table says it today. |
| `estimated_impact_kwh NUMERIC` | US-35 "anomalies prioritaires selon leur impact énergétique" | Sorting by priority needs a number. |
| `description TEXT` | US-33, US-40 (explainability) | The agent's text explanation, shown to the admin. |

`CHECK (resolved_at IS NULL OR resolved_at >= detected_at)`.

---

## Table 13 — `EVENT_SENSOR_VALUE` (the measurements that caused an event)

`id`, `event_id`, `sensor_id`, `payload_value` (json). US-34.

### Change 41 — Point to the measurement instead of copying it ✅

**Problem.** `payload_value` is a **copy** of a row from `SENSOR_HISTORY`. Two copies of the same data can diverge, and it takes up space twice.

```sql
CREATE TABLE event_sensor_value (
  event_id          BIGINT NOT NULL REFERENCES event(id) ON DELETE CASCADE,
  sensor_history_id BIGINT NOT NULL REFERENCES sensor_history(id) ON DELETE RESTRICT,
  PRIMARY KEY (event_id, sensor_history_id)
);
```

The sensor and the value are read through `sensor_history`. `sensor_id` and `payload_value` disappear, and so does the `id` (the pair is the key, like `BEHAVIOR_TARGET`).
`RESTRICT` protects the measurements that explain an event if the history is cleaned up one day.

**What you learn.** This is a *link table* (many-to-many): an event has several causes, and a measurement can explain several events.

---

## Table 14 — `SYSTEM_BEHAVIOR` (proposed / executed actions)

`id`, `event_id`, `actuator_id`, `command`, `command_value` (string), `requested_at`, `executed_at`. US-36 to US-49.

### Change 42 — A `status` for the action's life cycle ✅

**Why.** US-41 (validate / refuse), US-42 (automatic mode), US-43 ("état d'exécution") describe a **workflow**. `requested_at` / `executed_at` can't say "refused" or "failed".

```sql
status TEXT NOT NULL DEFAULT 'proposee'
  CHECK (status IN ('proposee', 'validee', 'refusee', 'executee', 'echec')),
mode   TEXT NOT NULL CHECK (mode IN ('manuel', 'automatique')),   -- US-42
CHECK (executed_at IS NULL OR executed_at >= requested_at)
```

Unlike equipment (no `status`, table 6), here the state can't be derived: it's a **decision** (from the admin or the system) that has to be recorded.

### Change 43 — Explanation and estimated saving ✅

| Column | User story |
| --- | --- |
| `reason TEXT` | US-40 "pourquoi une action est recommandée ou refusée" |
| `estimated_saving_kwh NUMERIC` | US-39 "économie estimée", US-38 "meilleure action" |

### Change 44 — `command_value` in `JSONB` ✅

`command_value` (text) becomes `JSONB`, the same format as the `payload` described in `ACTUATOR.configuration` (change 32): e.g. `{ "value": 60 }` for `SET_SPEED`, `null` for `OFF`.
**App rule:** `command` must be one of the actuator's commands, and the value must respect its `min` / `max`.

---

## Table 15 — `BEHAVIOR_TARGET` (equipment targeted by an action)

`behavior_id` + `equipment_id` (composite primary key). Already well designed. ✅

**What's good:** the primary key **is** the pair (`behavior_id`, `equipment_id`). It forbids targeting the same machine twice, with no extra `id` needed.

### Change 45 — Index on `equipment_id` + `CASCADE` ✅
- The primary key's index starts with `behavior_id`, so it doesn't speed up "all the actions that targeted this machine" (US-44): add an index on `equipment_id`.
- `ON DELETE CASCADE` from `SYSTEM_BEHAVIOR` (a target means nothing without its action).

### App rule — Always include the carrier machine ✅

`Database.md`: before executing, the app refuses if the command would make a requirement of the node of **each targeted equipment** false.
If the actuator's machine (the one that carries it) is not in `BEHAVIOR_TARGET`, its requirements **are not checked**. Turning off pump 1 would not check station P1's requirement!
→ The app always adds the carrier machine to the targets.

---

# Application notes (15 Dec 2026) 🛠️

All 45 changes are in `database/init/01_schema.sql` (schema v2, 17 tables), proven by `database/tests/check_rules.sql` (37 cases). Points that differ from, or complete, the text above:

| Change | What was applied | Why |
| --- | --- | --- |
| 19, 35 (EXCLUDE) | `coalesce(location_node_id, 0) WITH =` and `coalesce(equipment_id, 0) WITH =` instead of the plain columns | The unused scope column is NULL, and `NULL = NULL` is not "true" in SQL: as written, two overlapping targets of the **same station** would not be caught. A test proves the fix. |
| 22 (power required) | `jsonb_typeof(operating_parameters -> 'puissance_electrique') IS NOT DISTINCT FROM 'number'` | Required **and** numeric. `IS NOT DISTINCT FROM`, not `=`: a missing key gives NULL, and a CHECK whose result is NULL counts as passed. The first test run caught it. |
| 32 (commands list) | Same `IS NOT DISTINCT FROM 'array'` | Same NULL trap for a configuration without `commands`. |
| 21 (service list) | `pompe`, `moteur`, `serveur`, `lampe`, **`autre`** | Lyn's decision: keeps mockup 5's free-type machine (e.g. "Compresseur A"), simulated as a generic ON/OFF load. |
| 24, 31 (`external_id`) | The device's own name, e.g. `pompe-3-puissance`, `pompe-3-relais` | Lyn's decision: MQTT topics stay id-based (`ns4e/1/1/2/3/5/data`), so the broker's ACL keeps working. |
| 8 | Replaces the v1 trigger `check_location_node_parent()` | Declarative rule, as approved. The API checks the parent first to answer in plain French. |
| 5, 9, 28 (indexes) | No separate index when a UNIQUE constraint already starts with the column (`company (admin_id, name)`, `location_node (company_id, parent_id, name)`, `equipment (location_node_id, name)`, `sensor_threshold (sensor_id, ...)`) | The unique index serves the same queries; a second index would only slow writes. |
| Deletes refused | Reported by PostgreSQL as SQLSTATE `23503` (not `23001`) | `ON DELETE RESTRICT` raises a foreign-key violation. The API answers **409** for a refused delete and 422 for a write pointing to nothing. |
| Left open by the review | `event` → node/equipment: RESTRICT; `system_behavior` → `event`: CASCADE; `login_code` → `app_user`: CASCADE | Event history is kept; an action means nothing without its event; codes are short-lived. |
| 13 (demo seed) | `debit >= 80` aggregation `sum`; `pression >= 2` aggregation `min` | The flow of the pumps adds up; for pressure, the lowest reading decides. |
