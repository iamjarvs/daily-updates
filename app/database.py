from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

from app.dedup import (
    canonicalise_url,
    extract_domain,
    is_official_self_post,
    make_story_slug,
    titles_represent_same_story,
)
from app.models import IngestBatchRequest, IngestBatchResponse, MentionOut, SyncRunOut, SyndicatedOutlet


def get_db_path() -> Path:
    raw = os.environ.get("DB_PATH", "./data/daily_updates.db")
    path = Path(raw).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(get_db_path()), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


FORUM_SOURCE_TYPES = (
    "hackernews",
    "nvidia_forum",
    "github",
    "lobsters",
    "k8s_discuss",
    "nanog",
    "neteng_se",
    "forum",
)

ALL_SOURCE_TYPES = (
    "news",
    "press_release",
    "reddit",
    "linkedin",
    *FORUM_SOURCE_TYPES,
)


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS mentions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                canonical_url TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                source_type TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'brand_mention',
                outlet TEXT NOT NULL,
                author TEXT,
                summary TEXT NOT NULL DEFAULT '',
                published_at TEXT NOT NULL,
                discovered_at TEXT NOT NULL,
                story_key TEXT,
                also_listed_on TEXT NOT NULL DEFAULT '[]',
                tags TEXT NOT NULL DEFAULT '[]',
                is_syndicated INTEGER NOT NULL DEFAULT 0,
                is_favourite INTEGER NOT NULL DEFAULT 0
            );

            CREATE INDEX IF NOT EXISTS idx_mentions_published_at ON mentions(published_at DESC);
            CREATE INDEX IF NOT EXISTS idx_mentions_source_type ON mentions(source_type);
            CREATE INDEX IF NOT EXISTS idx_mentions_story_key ON mentions(story_key);

            CREATE TABLE IF NOT EXISTS sync_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                started_at TEXT NOT NULL,
                completed_at TEXT NOT NULL,
                status TEXT NOT NULL,
                sources_checked TEXT NOT NULL DEFAULT '[]',
                new_mentions INTEGER NOT NULL DEFAULT 0,
                syndications_merged INTEGER NOT NULL DEFAULT 0,
                duplicates_skipped INTEGER NOT NULL DEFAULT 0,
                rejected_self_posts INTEGER NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT ''
            );

            CREATE INDEX IF NOT EXISTS idx_sync_runs_completed_at ON sync_runs(completed_at DESC);
            """
        )
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(mentions)").fetchall()}
        if "category" not in cols:
            conn.execute("ALTER TABLE mentions ADD COLUMN category TEXT NOT NULL DEFAULT 'brand_mention'")
        if "is_favourite" not in cols:
            conn.execute("ALTER TABLE mentions ADD COLUMN is_favourite INTEGER NOT NULL DEFAULT 0")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_mentions_category ON mentions(category)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_mentions_is_favourite ON mentions(is_favourite)")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _row_to_mention(row: sqlite3.Row) -> MentionOut:
    raw_also = json.loads(row["also_listed_on"] or "[]")
    raw_tags = json.loads(row["tags"] or "[]")
    also = [SyndicatedOutlet(site=item["site"], url=item["url"]) for item in raw_also if "site" in item and "url" in item]
    return MentionOut(
        id=row["id"],
        canonical_url=row["canonical_url"],
        title=row["title"],
        source_type=row["source_type"],
        category=(row["category"] if "category" in row.keys() and row["category"] else "brand_mention"),
        outlet=row["outlet"],
        author=row["author"],
        summary=row["summary"],
        published_at=row["published_at"],
        discovered_at=row["discovered_at"],
        story_key=row["story_key"],
        also_listed_on=also,
        tags=raw_tags,
        is_syndicated=bool(row["is_syndicated"]) or len(also) > 0,
        is_favourite=bool(row["is_favourite"]) if "is_favourite" in row.keys() else False,
    )


def _row_to_run(row: sqlite3.Row) -> SyncRunOut:
    return SyncRunOut(
        id=row["id"],
        started_at=row["started_at"],
        completed_at=row["completed_at"],
        status=row["status"],
        sources_checked=json.loads(row["sources_checked"] or "[]"),
        new_mentions=row["new_mentions"],
        syndications_merged=row["syndications_merged"],
        duplicates_skipped=row["duplicates_skipped"],
        rejected_self_posts=row["rejected_self_posts"],
        notes=row["notes"],
    )


def _merge_also_listed(
    existing_also: list[dict[str, str]],
    primary_url: str,
    primary_outlet: str,
    additions: list[dict[str, str]],
) -> tuple[list[dict[str, str]], bool]:
    """Merge new syndicated outlets into existing_also without duplicating URLs or site names."""
    seen_urls = {canonicalise_url(primary_url)}
    seen_sites = {primary_outlet.strip().lower()}
    merged: list[dict[str, str]] = []

    for item in existing_also:
        c_url = canonicalise_url(item.get("url", ""))
        site = item.get("site", "").strip()
        if not c_url or not site:
            continue
        if c_url in seen_urls:
            continue
        seen_urls.add(c_url)
        seen_sites.add(site.lower())
        merged.append({"site": site, "url": c_url})

    added_any = False
    for item in additions:
        c_url = canonicalise_url(item.get("url", ""))
        site = item.get("site", "").strip() or extract_domain(c_url)
        if not c_url or not site:
            continue
        if is_official_self_post(c_url, None, site):
            continue
        if c_url in seen_urls or site.lower() in seen_sites:
            continue
        seen_urls.add(c_url)
        seen_sites.add(site.lower())
        merged.append({"site": site, "url": c_url})
        added_any = True

    return merged, added_any


def ingest_batch(payload: IngestBatchRequest) -> IngestBatchResponse:
    now_iso = _utc_now_iso()
    started_iso = payload.started_at or now_iso

    new_mentions = 0
    syndications_merged = 0
    duplicates_skipped = 0
    rejected_self_posts = 0

    with get_conn() as conn:
        for item in payload.mentions:
            canon_url = canonicalise_url(item.url)
            if not canon_url:
                duplicates_skipped += 1
                continue

            if is_official_self_post(canon_url, item.author, item.outlet):
                rejected_self_posts += 1
                continue

            incoming_also = [
                {"site": entry.site.strip(), "url": canonicalise_url(entry.url)}
                for entry in item.also_listed_on
                if entry.url and not is_official_self_post(entry.url, None, entry.site)
            ]

            # 1. Exact URL match (primary URL or already stored inside another mention's also_listed_on)
            exact_row = conn.execute(
                "SELECT * FROM mentions WHERE canonical_url = ?",
                (canon_url,),
            ).fetchone()

            if exact_row:
                if incoming_also:
                    existing_also = json.loads(exact_row["also_listed_on"] or "[]")
                    merged_also, changed = _merge_also_listed(
                        existing_also,
                        exact_row["canonical_url"],
                        exact_row["outlet"],
                        incoming_also,
                    )
                    if changed:
                        conn.execute(
                            "UPDATE mentions SET also_listed_on = ?, is_syndicated = 1 WHERE id = ?",
                            (json.dumps(merged_also), exact_row["id"]),
                        )
                        syndications_merged += 1
                        continue
                duplicates_skipped += 1
                continue

            # Check whether this URL already lives inside an existing row's also_listed_on JSON
            like_row = conn.execute(
                "SELECT id FROM mentions WHERE also_listed_on LIKE ?",
                (f"%{canon_url}%",),
            ).fetchone()
            if like_row:
                duplicates_skipped += 1
                continue

            # 2. Press release / news syndication grouping by story_key or headline similarity
            story_key = (item.story_key or "").strip().lower() or None
            item_category = item.category or "brand_mention"
            matched_story_row = None

            if story_key:
                matched_story_row = conn.execute(
                    "SELECT * FROM mentions WHERE story_key = ? AND category = ? ORDER BY id ASC LIMIT 1",
                    (story_key, item_category),
                ).fetchone()

            if not matched_story_row and item.source_type in ("news", "press_release"):
                cutoff = (datetime.now(timezone.utc) - timedelta(days=21)).isoformat()
                candidates = conn.execute(
                    """
                    SELECT * FROM mentions
                    WHERE source_type IN ('news', 'press_release')
                      AND category = ?
                      AND discovered_at >= ?
                    ORDER BY published_at DESC
                    LIMIT 250
                    """,
                    (item_category, cutoff),
                ).fetchall()
                for cand in candidates:
                    if titles_represent_same_story(item.title, cand["title"]):
                        matched_story_row = cand
                        break

            if matched_story_row:
                existing_also = json.loads(matched_story_row["also_listed_on"] or "[]")
                additions = [{"site": item.outlet, "url": canon_url}] + incoming_also
                merged_also, changed = _merge_also_listed(
                    existing_also,
                    matched_story_row["canonical_url"],
                    matched_story_row["outlet"],
                    additions,
                )
                if changed:
                    conn.execute(
                        "UPDATE mentions SET also_listed_on = ?, is_syndicated = 1 WHERE id = ?",
                        (json.dumps(merged_also), matched_story_row["id"]),
                    )
                    syndications_merged += 1
                else:
                    duplicates_skipped += 1
                continue

            # 3. Insert brand new mention
            published_at = (item.published_at or now_iso).strip()
            clean_also, _ = _merge_also_listed([], canon_url, item.outlet, incoming_also)
            computed_story_key = story_key or (
                make_story_slug(item.title) if item.source_type in ("news", "press_release") else None
            )
            clean_tags = sorted({t.strip().lower() for t in item.tags if t.strip()})

            conn.execute(
                """
                INSERT INTO mentions (
                    canonical_url, title, source_type, category, outlet, author, summary,
                    published_at, discovered_at, story_key, also_listed_on, tags, is_syndicated
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    canon_url,
                    item.title,
                    item.source_type,
                    item_category,
                    item.outlet,
                    item.author.strip() if item.author else None,
                    item.summary,
                    published_at,
                    now_iso,
                    computed_story_key,
                    json.dumps(clean_also),
                    json.dumps(clean_tags),
                    1 if (item.source_type == "press_release" or len(clean_also) > 0) else 0,
                ),
            )
            new_mentions += 1

        cursor = conn.execute(
            """
            INSERT INTO sync_runs (
                started_at, completed_at, status, sources_checked,
                new_mentions, syndications_merged, duplicates_skipped, rejected_self_posts, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                started_iso,
                now_iso,
                payload.status,
                json.dumps(payload.sources_checked),
                new_mentions,
                syndications_merged,
                duplicates_skipped,
                rejected_self_posts,
                payload.notes,
            ),
        )
        run_id = int(cursor.lastrowid)

    return IngestBatchResponse(
        run_id=run_id,
        new_mentions=new_mentions,
        syndications_merged=syndications_merged,
        duplicates_skipped=duplicates_skipped,
        rejected_self_posts=rejected_self_posts,
        total_received=len(payload.mentions),
    )


def list_mentions(
    source: str | None = None,
    category: str | None = None,
    favourites_only: bool = False,
    query: str | None = None,
    days: int | None = None,
    sort: str = "published",
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[MentionOut], int]:
    clauses: list[str] = []
    params: list[object] = []

    if favourites_only:
        clauses.append("is_favourite = 1")

    if category and category != "all":
        clauses.append("category = ?")
        params.append(category)

    if source and source != "all":
        if source == "news_press":
            clauses.append("source_type IN ('news', 'press_release')")
        elif source == "forums":
            placeholders = ", ".join("?" for _ in FORUM_SOURCE_TYPES)
            clauses.append(f"source_type IN ({placeholders})")
            params.extend(FORUM_SOURCE_TYPES)
        elif source == "community":
            community_types = ("reddit", "linkedin", *FORUM_SOURCE_TYPES)
            placeholders = ", ".join("?" for _ in community_types)
            clauses.append(f"source_type IN ({placeholders})")
            params.extend(community_types)
        elif source == "nanog_neteng":
            clauses.append("source_type IN ('nanog', 'neteng_se')")
        elif source == "k8s_lobsters":
            clauses.append("source_type IN ('k8s_discuss', 'lobsters')")
        else:
            clauses.append("source_type = ?")
            params.append(source)

    if days and days > 0:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        clauses.append("(published_at >= ? OR discovered_at >= ?)")
        params.extend([cutoff, cutoff])

    if query and query.strip():
        q_like = f"%{query.strip()}%"
        clauses.append(
            "(title LIKE ? OR summary LIKE ? OR outlet LIKE ? OR COALESCE(author, '') LIKE ? OR also_listed_on LIKE ? OR tags LIKE ?)"
        )
        params.extend([q_like, q_like, q_like, q_like, q_like, q_like])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    order_col = "discovered_at DESC, id DESC" if sort == "discovered" else "published_at DESC, id DESC"

    with get_conn() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM mentions {where_sql}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT * FROM mentions {where_sql} ORDER BY {order_col} LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()

    return [_row_to_mention(r) for r in rows], int(total)


def get_dedup_index(days: int = 60) -> list[dict[str, object]]:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, canonical_url, title, source_type, category, outlet, story_key, also_listed_on, published_at
            FROM mentions
            WHERE discovered_at >= ?
            ORDER BY published_at DESC
            LIMIT 500
            """,
            (cutoff,),
        ).fetchall()

    return [
        {
            "id": r["id"],
            "canonical_url": r["canonical_url"],
            "title": r["title"],
            "source_type": r["source_type"],
            "category": r["category"] or "brand_mention",
            "outlet": r["outlet"],
            "story_key": r["story_key"],
            "also_listed_on": [x.get("site") for x in json.loads(r["also_listed_on"] or "[]")],
            "published_at": r["published_at"],
        }
        for r in rows
    ]


def get_stats() -> dict[str, object]:
    cutoff_24h = (datetime.now(timezone.utc) - timedelta(hours=24)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    with get_conn() as conn:
        total = conn.execute("SELECT COUNT(*) FROM mentions").fetchone()[0]
        last_24h = conn.execute("SELECT COUNT(*) FROM mentions WHERE discovered_at >= ?", (cutoff_24h,)).fetchone()[0]
        brand_last_24h = conn.execute(
            "SELECT COUNT(*) FROM mentions WHERE category = 'brand_mention' AND discovered_at >= ?",
            (cutoff_24h,),
        ).fetchone()[0]
        intel_last_24h = conn.execute(
            "SELECT COUNT(*) FROM mentions WHERE category = 'ai_field_intel' AND discovered_at >= ?",
            (cutoff_24h,),
        ).fetchone()[0]
        by_cat_source_rows = conn.execute(
            "SELECT category, source_type, COUNT(*) AS cnt FROM mentions GROUP BY category, source_type"
        ).fetchall()
        syndicated_rows = conn.execute("SELECT also_listed_on FROM mentions WHERE is_syndicated = 1").fetchall()
        favourites_total = conn.execute("SELECT COUNT(*) FROM mentions WHERE is_favourite = 1").fetchone()[0]
        latest_run = conn.execute("SELECT * FROM sync_runs ORDER BY id DESC LIMIT 1").fetchone()
        total_runs = conn.execute("SELECT COUNT(*) FROM sync_runs").fetchone()[0]

    by_source = {st: 0 for st in ALL_SOURCE_TYPES}
    brand_by_source = {st: 0 for st in ALL_SOURCE_TYPES}
    intel_by_source = {st: 0 for st in ALL_SOURCE_TYPES}
    by_category = {"brand_mention": 0, "ai_field_intel": 0}

    for row in by_cat_source_rows:
        cat = row["category"] or "brand_mention"
        st = row["source_type"]
        cnt = int(row["cnt"])
        by_source[st] = by_source.get(st, 0) + cnt
        by_category[cat] = by_category.get(cat, 0) + cnt
        if cat == "ai_field_intel":
            intel_by_source[st] = intel_by_source.get(st, 0) + cnt
        else:
            brand_by_source[st] = brand_by_source.get(st, 0) + cnt

    extra_pickups = sum(len(json.loads(r["also_listed_on"] or "[]")) for r in syndicated_rows)
    brand_forums = sum(brand_by_source.get(st, 0) for st in FORUM_SOURCE_TYPES)
    all_forums = sum(by_source.get(st, 0) for st in FORUM_SOURCE_TYPES)

    return {
        "total_mentions": int(total),
        "new_last_24h": int(last_24h),
        "brand_mentions_total": by_category["brand_mention"],
        "brand_new_last_24h": int(brand_last_24h),
        "ai_field_intel_total": by_category["ai_field_intel"],
        "intel_new_last_24h": int(intel_last_24h),
        "by_category": by_category,
        "by_source": by_source,
        "brand_by_source": brand_by_source,
        "intel_by_source": intel_by_source,
        "news_and_press": brand_by_source["news"] + brand_by_source["press_release"],
        "brand_forums_total": int(brand_forums),
        "all_forums_total": int(all_forums),
        "favourites_total": int(favourites_total),
        "syndicated_pickups_consolidated": int(extra_pickups),
        "total_runs": int(total_runs),
        "latest_run": _row_to_run(latest_run).model_dump() if latest_run else None,
    }


def list_runs(limit: int = 50) -> list[SyncRunOut]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM sync_runs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [_row_to_run(r) for r in rows]


def set_mention_favourite(mention_id: int, is_favourite: bool | None = None) -> tuple[bool, int] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT is_favourite FROM mentions WHERE id = ?", (mention_id,)).fetchone()
        if not row:
            return None
        new_val = (1 if is_favourite else 0) if is_favourite is not None else (0 if row["is_favourite"] else 1)
        conn.execute("UPDATE mentions SET is_favourite = ? WHERE id = ?", (new_val, mention_id))
        fav_total = conn.execute("SELECT COUNT(*) FROM mentions WHERE is_favourite = 1").fetchone()[0]
        return bool(new_val), int(fav_total)


def delete_mention(mention_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM mentions WHERE id = ?", (mention_id,))
        return cur.rowcount > 0
