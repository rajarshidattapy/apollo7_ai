"""
knowledge_graph.py — Apollo7 Continuity Knowledge Graph

Purpose
-------
Conserve narrative continuity (characters, locations, props, relationships,
facts) across a long-running production — e.g. 300+ episodes of a series —
so downstream agents (Screenplay, Director, AI Critic) can check "is this
consistent with everything established so far" instead of re-deriving it
from raw scripts each time.

Model
-----
Every fact is a temporal interval on an (entity, predicate) pair:
    Mira Kade . location = "The Lighthouse"   valid_from=2, valid_until=3

Predicates in MUTABLE_PREDICATES (location, status, mood, ...) are expected
to change episode to episode — asserting a new value just closes the old
interval and opens a new one. Anything else is treated as a "hard" fact
(e.g. a prop's origin, a character's true name) — asserting a different
value for it raises a conflict for the Director/Editor to resolve, mirroring
the AI Critic gate in the production workflow, instead of silently
overwriting continuity.

Storage: a single SQLite file (default continuity.db). No external
dependencies — stdlib only — so it scales to hundreds of episodes without
standing up a separate database service.

CLI
---
    python knowledge_graph.py --seed-demo --show-conflicts \
        --export continuity_snapshot.json

The exported JSON is what apollo7_knowledge_graph.html reads (either via
the file picker, or you can point a static file server at the export path).
"""

import sqlite3
import json
import argparse
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any, Callable

# Predicates expected to change over the life of a series. Anything else
# asserted with a different value is treated as a continuity conflict
# rather than a silent update.
MUTABLE_PREDICATES = {
    "location", "status", "mood", "possession", "role", "allegiance",
    "appearance_note", "occupation", "relationship_status", "condition",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class KnowledgeGraph:
    def __init__(self, db_path: str = "continuity.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS episodes (
                id INTEGER PRIMARY KEY,
                number INTEGER UNIQUE NOT NULL,
                title TEXT,
                status TEXT DEFAULT 'queued',
                created_at TEXT
            );

            CREATE TABLE IF NOT EXISTS entities (
                id INTEGER PRIMARY KEY,
                type TEXT NOT NULL,               -- character | location | prop | faction
                name TEXT NOT NULL UNIQUE,
                first_episode INTEGER,
                created_at TEXT
            );

            CREATE TABLE IF NOT EXISTS facts (
                id INTEGER PRIMARY KEY,
                entity_id INTEGER NOT NULL,
                predicate TEXT NOT NULL,
                value TEXT NOT NULL,
                episode INTEGER NOT NULL,
                valid_from_episode INTEGER NOT NULL,
                valid_until_episode INTEGER,      -- NULL = still current
                confidence REAL DEFAULT 1.0,
                source_stage TEXT,                -- e.g. 'screenplay', 'director'
                created_at TEXT,
                FOREIGN KEY (entity_id) REFERENCES entities(id)
            );

            CREATE TABLE IF NOT EXISTS relationships (
                id INTEGER PRIMARY KEY,
                source_entity_id INTEGER NOT NULL,
                target_entity_id INTEGER NOT NULL,
                relation_type TEXT NOT NULL,
                episode INTEGER NOT NULL,
                valid_from_episode INTEGER NOT NULL,
                valid_until_episode INTEGER,
                created_at TEXT,
                FOREIGN KEY (source_entity_id) REFERENCES entities(id),
                FOREIGN KEY (target_entity_id) REFERENCES entities(id)
            );

            CREATE TABLE IF NOT EXISTS conflicts (
                id INTEGER PRIMARY KEY,
                entity_id INTEGER NOT NULL,
                predicate TEXT,
                old_fact_id INTEGER,
                new_fact_id INTEGER,
                episode_detected INTEGER,
                severity TEXT,                    -- 'hard' | 'soft'
                description TEXT,
                resolved INTEGER DEFAULT 0,
                created_at TEXT,
                FOREIGN KEY (entity_id) REFERENCES entities(id)
            );
            """
        )
        self.conn.commit()

    # ---------------------------------------------------------- episodes --
    def add_episode(self, number: int, title: str = "", status: str = "queued") -> int:
        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO episodes (number, title, status, created_at) VALUES (?,?,?,?) "
            "ON CONFLICT(number) DO UPDATE SET title=excluded.title, status=excluded.status",
            (number, title, status, now_iso()),
        )
        self.conn.commit()
        cur.execute("SELECT id FROM episodes WHERE number=?", (number,))
        return cur.fetchone()["id"]

    # ----------------------------------------------------------- entities --
    def get_or_create_entity(self, name: str, type_: str, first_episode: int = 1) -> int:
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM entities WHERE name=?", (name,))
        row = cur.fetchone()
        if row:
            return row["id"]
        cur.execute(
            "INSERT INTO entities (type, name, first_episode, created_at) VALUES (?,?,?,?)",
            (type_, name, first_episode, now_iso()),
        )
        self.conn.commit()
        return cur.lastrowid

    # -------------------------------------------------------------- facts --
    def assert_fact(self, entity_name: str, predicate: str, value: str, episode: int,
                     type_: str = "character", source_stage: str = "screenplay",
                     confidence: float = 1.0) -> Dict[str, Any]:
        """
        Record entity_name.predicate = value as of `episode`.
        Closes any prior open interval for the same (entity, predicate).
        If predicate is NOT in MUTABLE_PREDICATES and the value actually
        changed, also raises a conflict — the fact is still recorded (it's
        what the script says), but flagged for review.
        """
        entity_id = self.get_or_create_entity(entity_name, type_, first_episode=episode)
        cur = self.conn.cursor()
        cur.execute(
            "SELECT * FROM facts WHERE entity_id=? AND predicate=? AND valid_until_episode IS NULL "
            "ORDER BY valid_from_episode DESC LIMIT 1",
            (entity_id, predicate),
        )
        prior = cur.fetchone()

        conflict_id = None
        if prior and prior["value"] != value:
            if predicate not in MUTABLE_PREDICATES:
                cur.execute(
                    "INSERT INTO conflicts (entity_id, predicate, old_fact_id, new_fact_id, "
                    "episode_detected, severity, description, created_at) VALUES (?,?,?,?,?,?,?,?)",
                    (entity_id, predicate, prior["id"], None, episode, "hard",
                     f"{entity_name}.{predicate} changed from '{prior['value']}' to '{value}' "
                     f"between episode {prior['valid_from_episode']} and {episode} "
                     f"(immutable predicate — needs Director review)",
                     now_iso()),
                )
                conflict_id = cur.lastrowid
            cur.execute("UPDATE facts SET valid_until_episode=? WHERE id=?", (episode, prior["id"]))

        cur.execute(
            "INSERT INTO facts (entity_id, predicate, value, episode, valid_from_episode, "
            "valid_until_episode, confidence, source_stage, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (entity_id, predicate, value, episode, episode, None, confidence, source_stage, now_iso()),
        )
        fact_id = cur.lastrowid
        if conflict_id:
            cur.execute("UPDATE conflicts SET new_fact_id=? WHERE id=?", (fact_id, conflict_id))
        self.conn.commit()
        return {"fact_id": fact_id, "conflict": conflict_id is not None, "conflict_id": conflict_id}

    # ------------------------------------------------------- relationships --
    def assert_relationship(self, source_name: str, target_name: str, relation_type: str,
                             episode: int, source_type: str = "character",
                             target_type: str = "character") -> int:
        sid = self.get_or_create_entity(source_name, source_type, episode)
        tid = self.get_or_create_entity(target_name, target_type, episode)
        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO relationships (source_entity_id, target_entity_id, relation_type, "
            "episode, valid_from_episode, valid_until_episode, created_at) VALUES (?,?,?,?,?,?,?)",
            (sid, tid, relation_type, episode, episode, None, now_iso()),
        )
        self.conn.commit()
        return cur.lastrowid

    # -------------------------------------------------------------- reads --
    def get_entity_state(self, entity_name: str, at_episode: int) -> Dict[str, str]:
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM entities WHERE name=?", (entity_name,))
        row = cur.fetchone()
        if not row:
            return {}
        cur.execute(
            "SELECT predicate, value FROM facts WHERE entity_id=? AND valid_from_episode<=? "
            "AND (valid_until_episode IS NULL OR valid_until_episode>?) "
            "ORDER BY valid_from_episode ASC",
            (row["id"], at_episode, at_episode),
        )
        return {r["predicate"]: r["value"] for r in cur.fetchall()}

    def get_timeline(self, entity_name: str) -> List[Dict[str, Any]]:
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM entities WHERE name=?", (entity_name,))
        row = cur.fetchone()
        if not row:
            return []
        cur.execute(
            "SELECT predicate, value, valid_from_episode, valid_until_episode FROM facts "
            "WHERE entity_id=? ORDER BY valid_from_episode ASC",
            (row["id"],),
        )
        return [dict(r) for r in cur.fetchall()]

    def detect_conflicts(self) -> List[Dict[str, Any]]:
        cur = self.conn.cursor()
        cur.execute(
            "SELECT c.*, e.name as entity_name FROM conflicts c JOIN entities e ON c.entity_id=e.id "
            "WHERE c.resolved=0 ORDER BY c.episode_detected ASC"
        )
        return [dict(r) for r in cur.fetchall()]

    def resolve_conflict(self, conflict_id: int):
        self.conn.execute("UPDATE conflicts SET resolved=1 WHERE id=?", (conflict_id,))
        self.conn.commit()

    # ---------------------------------------------------- ingestion hook --
    def ingest_episode(self, episode_number: int, title: str,
                        extractor: Optional[Callable[[int, str], List[Dict[str, Any]]]] = None,
                        script_text: str = "") -> List[Dict[str, Any]]:
        """
        Pluggable ingestion point. Pass `extractor(episode_number, script_text)`
        — e.g. an LLM call that returns a list of fact/relationship dicts —
        to auto-populate the graph from a screenplay. Without an extractor,
        this just registers the episode on the timeline.

        Expected item shape:
          {"kind": "fact", "entity": str, "predicate": str, "value": str,
           "type": "character"|"location"|"prop"|"faction", "source_stage": str}
          {"kind": "relationship", "source": str, "target": str,
           "relation_type": str, "source_type": str, "target_type": str}
        """
        self.add_episode(episode_number, title, status="ingested" if extractor else "queued")
        if not extractor:
            return []
        results = []
        for item in extractor(episode_number, script_text):
            if item["kind"] == "fact":
                results.append(self.assert_fact(
                    item["entity"], item["predicate"], item["value"], episode_number,
                    type_=item.get("type", "character"),
                    source_stage=item.get("source_stage", "screenplay"),
                ))
            elif item["kind"] == "relationship":
                self.assert_relationship(
                    item["source"], item["target"], item["relation_type"], episode_number,
                    source_type=item.get("source_type", "character"),
                    target_type=item.get("target_type", "character"),
                )
        return results

    # --------------------------------------------------- export for UI --
    def export_snapshot(self, path: str = "continuity_snapshot.json") -> str:
        cur = self.conn.cursor()

        cur.execute("SELECT * FROM episodes ORDER BY number ASC")
        episodes = [dict(r) for r in cur.fetchall()]

        cur.execute("SELECT * FROM entities ORDER BY name ASC")
        entities = [dict(r) for r in cur.fetchall()]

        cur.execute("SELECT * FROM facts ORDER BY valid_from_episode ASC")
        facts = [dict(r) for r in cur.fetchall()]

        cur.execute("SELECT * FROM relationships ORDER BY valid_from_episode ASC")
        relationships = [dict(r) for r in cur.fetchall()]

        cur.execute(
            "SELECT c.*, e.name as entity_name FROM conflicts c JOIN entities e ON c.entity_id=e.id "
            "ORDER BY episode_detected ASC"
        )
        conflicts = [dict(r) for r in cur.fetchall()]

        max_ep = max([e["number"] for e in episodes], default=0)
        for ent in entities:
            ent["state"] = self.get_entity_state(ent["name"], max_ep)

        snapshot = {
            "generated_at": now_iso(),
            "max_episode": max_ep,
            "episodes": episodes,
            "entities": entities,
            "facts": facts,
            "relationships": relationships,
            "conflicts": conflicts,
        }
        with open(path, "w") as f:
            json.dump(snapshot, f, indent=2)
        return path


# ---------------------------------------------------------------------------
# Demo seed data — a small, temporally interesting slice of a 300-episode
# series so the graph (and the HTML UI) have something real to render
# without needing screenplay ingestion wired up yet.
# ---------------------------------------------------------------------------

def seed_demo(kg: KnowledgeGraph):
    kg.add_episode(1, "Overslept", status="done")
    kg.add_episode(2, "Frosted Glass", status="done")
    kg.add_episode(3, "The Long Corridor", status="done")
    kg.add_episode(4, "Salt and Static", status="done")
    kg.add_episode(5, "What the House Knew", status="queued")

    kg.assert_fact("Mira Kade", "status", "alive", 1, type_="character")
    kg.assert_fact("Mira Kade", "location", "Coastal Precinct", 1, type_="character")
    kg.assert_fact("Mira Kade", "role", "detective", 1, type_="character")
    kg.assert_fact("Mira Kade", "location", "The Lighthouse", 2, type_="character")
    kg.assert_fact("Mira Kade", "mood", "guarded", 2, type_="character")
    kg.assert_fact("Mira Kade", "location", "Undercroft", 3, type_="character")
    kg.assert_fact("Mira Kade", "possession", "brass key", 3, type_="character")

    kg.assert_fact("Jonas Wren", "status", "alive", 1, type_="character")
    kg.assert_fact("Jonas Wren", "occupation", "lighthouse keeper", 1, type_="character")
    kg.assert_fact("Jonas Wren", "status", "missing", 2, type_="character")
    kg.assert_fact("Jonas Wren", "status", "alive", 4, type_="character")

    kg.assert_fact("The Lighthouse", "condition", "abandoned", 1, type_="location")
    kg.assert_fact("The Lighthouse", "condition", "under investigation", 2, type_="location")

    kg.assert_fact("Brass Key", "possession", "Mira Kade", 3, type_="prop")
    # Deliberately contradictory "origin" (immutable predicate) to demonstrate
    # hard-conflict detection:
    kg.assert_fact("Brass Key", "origin", "found in Undercroft", 3, type_="prop")
    kg.assert_fact("Brass Key", "origin", "given by Jonas Wren", 4, type_="prop")

    kg.assert_relationship("Mira Kade", "Jonas Wren", "investigating", 1)
    kg.assert_relationship("Mira Kade", "The Lighthouse", "stationed_at", 2, target_type="location")
    kg.assert_relationship("Mira Kade", "Brass Key", "possesses", 3, target_type="prop")


def main():
    parser = argparse.ArgumentParser(description="Apollo7 Continuity Knowledge Graph")
    parser.add_argument("--db", default="continuity.db", help="SQLite file path")
    parser.add_argument("--seed-demo", action="store_true", help="Seed demo data")
    parser.add_argument("--export", default="continuity_snapshot.json", help="Export snapshot JSON path")
    parser.add_argument("--show-conflicts", action="store_true")
    args = parser.parse_args()

    kg = KnowledgeGraph(args.db)

    if args.seed_demo:
        seed_demo(kg)
        print(f"Seeded demo data into {args.db}")

    if args.show_conflicts:
        for c in kg.detect_conflicts():
            print(f"[{c['severity'].upper()}] ep{c['episode_detected']} "
                  f"{c['entity_name']}.{c['predicate']}: {c['description']}")

    path = kg.export_snapshot(args.export)
    print(f"Snapshot exported to {path}")


if __name__ == "__main__":
    main()