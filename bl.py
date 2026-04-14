#!/usr/bin/env python3
"""boundary-log (bl) — track personal boundaries and how well you hold them."""

import sqlite3
import os
from datetime import datetime, timedelta
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box

# ── Storage ───────────────────────────────────────────────────────────────────

DB_DIR = Path.home() / ".boundary-log"
DB_PATH = DB_DIR / "data.db"

console = Console()


def get_conn() -> sqlite3.Connection:
    DB_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS boundaries (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            content    TEXT    NOT NULL,
            tag        TEXT,
            created_at TEXT    NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            boundary_id INTEGER NOT NULL REFERENCES boundaries(id) ON DELETE CASCADE,
            result      TEXT    NOT NULL CHECK(result IN ('held','cracked','avoided')),
            note        TEXT,
            created_at  TEXT    NOT NULL
        )
    """)
    conn.commit()
    return conn


# ── Helpers ───────────────────────────────────────────────────────────────────

def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def hold_rate(held: int, cracked: int) -> float | None:
    """held / (held + cracked); None if no relevant events."""
    denom = held + cracked
    return held / denom if denom > 0 else None


def rate_color(rate: float | None) -> str:
    if rate is None:
        return "dim"
    if rate >= 0.80:
        return "green"
    if rate >= 0.50:
        return "yellow"
    return "red"


def rate_str(rate: float | None) -> str:
    if rate is None:
        return "—"
    return f"{rate * 100:.0f}%"


def days_since(created_at: str) -> int:
    dt = datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S")
    return (datetime.now() - dt).days


RESULT_ICON = {
    "held":    "✅",
    "cracked": "💥",
    "avoided": "🫥",
}

TAG_COLORS = {
    "work":         "cyan",
    "relationship": "magenta",
    "self":         "blue",
}


def get_boundary_or_exit(conn: sqlite3.Connection, bid: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM boundaries WHERE id = ?", (bid,)).fetchone()
    if row is None:
        console.print(f"[red]边界 #{bid} 不存在。[/red]")
        raise SystemExit(1)
    return row


# ── Commands ──────────────────────────────────────────────────────────────────

@click.group()
def cli():
    """bl — 记录你的边界，观察你守住了几次。"""


@cli.command()
@click.argument("content")
@click.option("--tag", "-t", type=click.Choice(["work", "relationship", "self"]),
              default=None, help="边界分类")
def add(content: str, tag: str | None):
    """添加一条边界记录。

    \b
    示例：
      bl add "不在晚上10点后回工作消息"
      bl add "不替别人承担情绪" --tag relationship
    """
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO boundaries (content, tag, created_at) VALUES (?, ?, ?)",
            (content, tag, now_iso()),
        )
        bid = cur.lastrowid
    tag_str = f"  [{tag}]" if tag else ""
    console.print(f"[green]✓[/green] 已添加边界 [bold]#{bid}[/bold]：{content}{tag_str}")


@cli.command()
@click.argument("boundary_id", type=int)
@click.option("--result", "-r",
              type=click.Choice(["held", "cracked", "avoided"]),
              required=True,
              help="held=守住了 / cracked=裂了 / avoided=没遇到")
@click.option("--note", "-n", default=None, help="备注")
def test(boundary_id: int, result: str, note: str | None):
    """记录一次边界测试事件。

    \b
    示例：
      bl test 1 --result held
      bl test 1 --result cracked --note "对方催了三次，我还是回了"
    """
    with get_conn() as conn:
        boundary = get_boundary_or_exit(conn, boundary_id)
        conn.execute(
            "INSERT INTO events (boundary_id, result, note, created_at) VALUES (?, ?, ?, ?)",
            (boundary_id, result, note, now_iso()),
        )
    icon = RESULT_ICON[result]
    note_str = f"  — {note}" if note else ""
    console.print(
        f"{icon} 边界 [bold]#{boundary_id}[/bold]「{boundary['content']}」→ {result}{note_str}"
    )


@cli.command("log")
def log_cmd():
    """查看所有边界列表，带颜色和执行率。"""
    with get_conn() as conn:
        boundaries = conn.execute(
            "SELECT * FROM boundaries ORDER BY id"
        ).fetchall()

        if not boundaries:
            console.print("[dim]还没有边界记录。用 [bold]bl add[/bold] 添加一条。[/dim]")
            return

        table = Table(
            box=box.ROUNDED,
            show_header=True,
            header_style="bold",
            expand=False,
        )
        table.add_column("#", style="dim", justify="right", width=4)
        table.add_column("边界内容", min_width=20)
        table.add_column("标签", justify="center", width=12)
        table.add_column("已创建", justify="right", width=8)
        table.add_column("测试次数", justify="right", width=8)
        table.add_column("执行率", justify="right", width=8)

        for b in boundaries:
            stats = conn.execute(
                """SELECT
                       SUM(result='held')    AS held,
                       SUM(result='cracked') AS cracked,
                       COUNT(*)              AS total
                   FROM events WHERE boundary_id = ?""",
                (b["id"],),
            ).fetchone()

            held    = stats["held"]    or 0
            cracked = stats["cracked"] or 0
            total   = stats["total"]   or 0
            rate    = hold_rate(held, cracked)
            color   = rate_color(rate)

            tag = b["tag"] or "—"
            tag_color = TAG_COLORS.get(b["tag"] or "", "dim")
            tag_text = Text(tag, style=tag_color)

            rate_text = Text(rate_str(rate), style=f"bold {color}")

            days_text = f"{days_since(b['created_at'])}天"

            table.add_row(
                str(b["id"]),
                b["content"],
                tag_text,
                days_text,
                str(total),
                rate_text,
            )

    console.print(table)


@cli.command()
@click.argument("boundary_id", type=int)
def show(boundary_id: int):
    """查看某条边界的详细历史事件时间线。

    \b
    示例：
      bl show 1
    """
    with get_conn() as conn:
        boundary = get_boundary_or_exit(conn, boundary_id)
        events = conn.execute(
            "SELECT * FROM events WHERE boundary_id = ? ORDER BY created_at",
            (boundary_id,),
        ).fetchall()

        stats = conn.execute(
            """SELECT
                   SUM(result='held')    AS held,
                   SUM(result='cracked') AS cracked,
                   COUNT(*)              AS total
               FROM events WHERE boundary_id = ?""",
            (boundary_id,),
        ).fetchone()

    held    = stats["held"]    or 0
    cracked = stats["cracked"] or 0
    total   = stats["total"]   or 0
    rate    = hold_rate(held, cracked)

    tag_str = f"  [{boundary['tag']}]" if boundary["tag"] else ""
    header = (
        f"[bold]#{boundary['id']}[/bold] {boundary['content']}{tag_str}\n"
        f"创建于 {boundary['created_at']}  |  "
        f"共测试 {total} 次  |  执行率 "
        f"[{rate_color(rate)} bold]{rate_str(rate)}[/{rate_color(rate)} bold]"
    )
    console.print(Panel(header, expand=False))

    if not events:
        console.print("[dim]暂无测试记录。[/dim]")
        return

    table = Table(box=box.SIMPLE, show_header=True, header_style="bold dim")
    table.add_column("时间", width=20)
    table.add_column("结果", width=10)
    table.add_column("备注")

    for e in events:
        icon = RESULT_ICON[e["result"]]
        result_text = Text(f"{icon} {e['result']}", style={
            "held":    "green",
            "cracked": "red",
            "avoided": "dim",
        }[e["result"]])
        table.add_row(e["created_at"], result_text, e["note"] or "")

    console.print(table)


@cli.command()
def stats():
    """整体统计面板。"""
    with get_conn() as conn:
        total_boundaries = conn.execute("SELECT COUNT(*) FROM boundaries").fetchone()[0]
        total_events     = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        held_count       = conn.execute("SELECT COUNT(*) FROM events WHERE result='held'").fetchone()[0]
        cracked_count    = conn.execute("SELECT COUNT(*) FROM events WHERE result='cracked'").fetchone()[0]

        overall_rate = hold_rate(held_count, cracked_count)

        # Top 3 hardest (most cracked)
        hardest = conn.execute("""
            SELECT b.id, b.content,
                   SUM(e.result='cracked') AS crack_cnt,
                   SUM(e.result='held')    AS held_cnt
            FROM boundaries b
            JOIN events e ON e.boundary_id = b.id
            GROUP BY b.id
            HAVING crack_cnt > 0
            ORDER BY crack_cnt DESC
            LIMIT 3
        """).fetchall()

        # Activity last 7 days
        since = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
        recent_count = conn.execute(
            "SELECT COUNT(DISTINCT boundary_id) FROM events WHERE created_at >= ?",
            (since,),
        ).fetchone()[0]
        recent_total = conn.execute(
            "SELECT COUNT(*) FROM events WHERE created_at >= ?",
            (since,),
        ).fetchone()[0]

    color = rate_color(overall_rate)

    lines = []
    lines.append(f"  总边界数       [bold]{total_boundaries}[/bold]")
    lines.append(f"  总测试次数     [bold]{total_events}[/bold]")
    lines.append(
        f"  整体执行率     [bold {color}]{rate_str(overall_rate)}[/bold {color}]"
        f"  (守住 {held_count} / 裂了 {cracked_count})"
    )
    lines.append("")
    lines.append(f"  [bold]最难守住的边界 TOP 3[/bold]（cracked 最多）")

    if hardest:
        for i, row in enumerate(hardest, 1):
            r = hold_rate(row["held_cnt"] or 0, row["crack_cnt"] or 0)
            lines.append(
                f"    {i}. #{row['id']} {row['content']}"
                f"  💥{row['crack_cnt']}次  执行率 [{rate_color(r)} bold]{rate_str(r)}[/{rate_color(r)} bold]"
            )
    else:
        lines.append("    暂无 cracked 记录，保持！")

    lines.append("")
    lines.append(
        f"  [bold]最近 7 天[/bold]  测试了 {recent_count} 条边界，共 {recent_total} 次事件"
    )

    panel_text = "\n".join(lines)
    console.print(Panel(panel_text, title="[bold]boundary-log 统计[/bold]", expand=False))


@cli.command()
@click.argument("boundary_id", type=int)
def delete(boundary_id: int):
    """删除一条边界记录（含所有测试记录）。

    \b
    示例：
      bl delete 3
    """
    with get_conn() as conn:
        boundary = get_boundary_or_exit(conn, boundary_id)
        event_count = conn.execute(
            "SELECT COUNT(*) FROM events WHERE boundary_id = ?", (boundary_id,)
        ).fetchone()[0]

        console.print(
            f"[yellow]即将删除边界 #{boundary_id}：[/yellow]「{boundary['content']}」"
            f"  （含 {event_count} 条测试记录）"
        )
        confirmed = click.confirm("确认删除？", default=False)
        if not confirmed:
            console.print("[dim]已取消。[/dim]")
            return

        conn.execute("DELETE FROM events WHERE boundary_id = ?", (boundary_id,))
        conn.execute("DELETE FROM boundaries WHERE id = ?", (boundary_id,))

    console.print(f"[green]✓[/green] 边界 #{boundary_id} 已删除。")


if __name__ == "__main__":
    cli()
