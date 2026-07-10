import csv
import io
import json
import re
from pathlib import Path
from typing import cast

from heimdall.models.scoring import RankingResult
from heimdall.models.session import AuditSession

# Maximum possible raw score: 7 pillars × 100 points each
MAX_RAW_SCORE = 700.0
FINAL_SCALE = 20.0
PILLAR_ORDER = [
    "documentation",
    "engineering",
    "infrastructure",
    "mlops",
    "runtime",
    "security",
    "testing",
]


def _slug(text: str) -> str:
    """Convert text to filesystem-safe slug."""
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


class ReportGenerator:
    """Generates human-readable and machine-readable reports from an AuditSession."""

    @classmethod
    def _get_template_dir(cls) -> Path:
        return Path(__file__).parent / "templates"

    # ─────────────────────────────────────────────────────────
    # Main entry points
    # ─────────────────────────────────────────────────────────

    @classmethod
    def generate_all(cls, session: AuditSession) -> None:
        session.reports["json"] = cls.generate_json(session)
        session.reports["markdown"] = cls.generate_final_report(session)
        session.reports["html"] = cls.generate_html(session)
        session.reports["csv"] = cls.generate_csv(session)

    @classmethod
    def save_all_reports(cls, session: AuditSession, output_dir: Path) -> list[Path]:
        """Save all reports to disk: one per team + one final combined report."""
        output_dir.mkdir(parents=True, exist_ok=True)
        saved: list[Path] = []

        # Individual per-team reports
        for repo_id in session.repositories:
            report_md = cls.generate_team_report(session, repo_id)
            meta = cls._get_team_metadata(session, repo_id)
            team_slug = _slug(meta.get("team", repo_id[:8]))
            path = output_dir / f"{team_slug}_report.md"
            path.write_text(report_md, encoding="utf-8")
            saved.append(path)

        # Final combined report (leaderboard)
        final_md = cls.generate_final_report(session)
        final_path = output_dir / "final_report.md"
        final_path.write_text(final_md, encoding="utf-8")
        saved.append(final_path)

        # JSON and CSV
        json_path = output_dir / f"{session.session_id}.json"
        json_path.write_text(cls.generate_json(session), encoding="utf-8")
        saved.append(json_path)

        csv_path = output_dir / f"{session.session_id}.csv"
        csv_path.write_text(cls.generate_csv(session), encoding="utf-8")
        saved.append(csv_path)

        return saved

    # ─────────────────────────────────────────────────────────
    # Individual team report
    # ─────────────────────────────────────────────────────────

    @classmethod
    def generate_team_report(cls, session: AuditSession, repo_id: str) -> str:
        """Generate a detailed Markdown report for a single team / repository."""
        meta = cls._get_team_metadata(session, repo_id)
        repo_state = session.repositories.get(repo_id, {})

        lines: list[str] = []

        # ── Header ──────────────────────────────────────────
        team_name = meta.get("team", "Unknown Team")
        project_name = meta.get("name", "")
        leader = meta.get("leader", "")
        source_uri = meta.get("source_uri", "")

        lines.append(f"# Heimdall Audit Report — {team_name}")
        lines.append("")
        lines.append("## Team Information")
        lines.append("")
        lines.append(f"| Field | Value |")
        lines.append(f"| --- | --- |")
        lines.append(f"| **Team** | {team_name} |")
        if project_name:
            lines.append(f"| **Project Name** | {project_name} |")
        if leader:
            lines.append(f"| **Team Leader** | {leader} |")
        if source_uri:
            lines.append(f"| **Repository** | {source_uri} |")
        lines.append(f"| **Session ID** | `{session.session_id}` |")
        lines.append(f"| **Profile** | {session.profile} |")
        lines.append(f"| **Evaluated At** | {session.completed_at or session.created_at} |")
        lines.append("")

        # ── Pillar Scores ────────────────────────────────────
        lines.append("## Pillar Scores")
        lines.append("")
        lines.append("Each pillar is scored 0–100. The **Relative Bonus** is derived from")
        lines.append("how this team performed relative to all other teams (Robust Z-score → tanh formula).")
        lines.append("")
        lines.append("| Pillar | Raw Score (0–100) | Relative Bonus | Adjusted Score |")
        lines.append("| --- | --- | --- | --- |")

        pillar_scores = {}
        if isinstance(repo_state, dict):
            pillar_scores = repo_state.get("pillar_scores", {})
        else:
            pillar_scores = getattr(repo_state, "pillar_scores", {})

        total_absolute = 0.0
        total_adjusted = 0.0
        total_weight = 0.0

        pillars_present = sorted(pillar_scores.keys()) if pillar_scores else []

        for pillar in pillars_present:
            score_obj = pillar_scores[pillar]
            if isinstance(score_obj, dict):
                absolute = float(score_obj.get("absolute", 0.0))
                weight = float(score_obj.get("weight", 1.0))
                bonus = float(score_obj.get("relative_bonus", 0.0))
                adjusted = float(score_obj.get("adjusted", absolute))
            else:
                absolute = float(getattr(score_obj, "absolute", 0.0))
                weight = float(getattr(score_obj, "weight", 1.0))
                bonus = float(getattr(score_obj, "relative_bonus", 0.0))
                adjusted = float(getattr(score_obj, "adjusted", absolute))

            total_absolute += absolute * weight
            total_adjusted += adjusted * weight
            total_weight += weight

            bonus_str = f"{bonus * 100:+.1f}%" if bonus != 0.0 else "—"
            lines.append(
                f"| **{pillar.title()}** | {absolute:.1f} | {bonus_str} | {adjusted:.1f} |"
            )

        lines.append("")

        # ── Summary ──────────────────────────────────────────
        raw_total = total_absolute / total_weight if total_weight > 0 else 0.0
        adj_total = total_adjusted / total_weight if total_weight > 0 else 0.0
        # Scale: average of 0-100 pillars → scale to /20
        # total_absolute is sum of (absolute * weight), divide by total pillars×100 × scale
        technical_score = (total_adjusted / MAX_RAW_SCORE) * FINAL_SCALE if total_weight > 0 else 0.0

        lines.append("## Score Summary")
        lines.append("")
        lines.append("| Metric | Value |")
        lines.append("| --- | --- |")
        lines.append(f"| **Raw Total (weighted avg, 0–100)** | {raw_total:.2f} |")
        lines.append(f"| **Adjusted Total (with bonus)** | {adj_total:.2f} |")
        lines.append(f"| **Technical Score (out of 20)** | **{technical_score:.2f} / 20** |")
        lines.append("")

        # ── Evidence / Findings ──────────────────────────────
        lines.append("## Audit Evidence")
        lines.append("")

        audit_results = {}
        if isinstance(repo_state, dict):
            audit_results = repo_state.get("audit_results", {})
        else:
            audit_results = getattr(repo_state, "audit_results", {})

        if not audit_results:
            lines.append("*No detailed audit evidence recorded.*")
        else:
            for plugin_name in sorted(audit_results.keys()):
                result_data = audit_results[plugin_name]
                if isinstance(result_data, dict):
                    pillar = result_data.get("pillar", plugin_name)
                    abs_score = float(result_data.get("absolute_score", 0.0))
                    evidence_list = result_data.get("evidence", [])
                    rules_passed = result_data.get("rules_passed", 0)
                    rules_failed = result_data.get("rules_failed", 0)
                else:
                    pillar = getattr(result_data, "pillar", plugin_name)
                    abs_score = float(getattr(result_data, "absolute_score", 0.0))
                    evidence_list = getattr(result_data, "evidence", [])
                    rules_passed = getattr(result_data, "rules_passed", 0)
                    rules_failed = getattr(result_data, "rules_failed", 0)

                lines.append(f"### {pillar.title()} (`{abs_score:.1f} / 10`)")
                if rules_passed or rules_failed:
                    lines.append(f"*Checks passed: {rules_passed} | failed: {rules_failed}*")
                lines.append("")

                if evidence_list:
                    for ev in evidence_list:
                        if isinstance(ev, dict):
                            msg = ev.get("message", "")
                            category = ev.get("category", "")
                            severity = ev.get("severity", "info")
                        else:
                            msg = getattr(ev, "message", "")
                            category = getattr(ev, "category", "")
                            severity = str(getattr(ev, "severity", "info"))

                        severity_icon = {
                            "critical": "🔴",
                            "error": "🟠",
                            "warning": "🟡",
                            "info": "🔵",
                        }.get(str(severity).lower(), "⚪")
                        cat_str = f" `[{category}]`" if category else ""
                        lines.append(f"- {severity_icon}{cat_str} {msg}")
                    lines.append("")
                else:
                    lines.append("*No evidence items recorded.*")
                    lines.append("")

        return "\n".join(lines)

    # ─────────────────────────────────────────────────────────
    # Final combined / leaderboard report
    # ─────────────────────────────────────────────────────────

    @classmethod
    def generate_final_report(cls, session: AuditSession) -> str:
        """Generate the combined final leaderboard Markdown report."""
        lines: list[str] = []

        lines.append("# Heimdall Competition — Final Report")
        lines.append("")
        lines.append("## Session Details")
        lines.append("")
        lines.append(f"| Field | Value |")
        lines.append(f"| --- | --- |")
        lines.append(f"| **Session ID** | `{session.session_id}` |")
        lines.append(f"| **Mode** | {session.mode.value} |")
        lines.append(f"| **Profile** | {session.profile} |")
        lines.append(f"| **Duration** | {session.duration_s:.2f}s |")
        lines.append(f"| **Teams Evaluated** | {len(session.repositories)} |")
        lines.append(f"| **Date** | {session.completed_at or session.created_at} |")
        lines.append("")

        # ── Leaderboard ──────────────────────────────────────
        lines.append("## Leaderboard (Score out of 20)")
        lines.append("")
        lines.append("> Technical Score = (Sum of Adjusted Pillar Scores / 700) × 20")
        lines.append("> Relative Bonus = tanh-smoothed Robust Z-score comparison across all teams")
        lines.append("")

        if not session.rankings:
            lines.append("*No rankings available.*")
        else:
            lines.append("| # | Team | Technical Score (/20) | Base Score | Bonus | Team Leader |")
            lines.append("| --- | --- | --- | --- | --- | --- |")

            for rank in session.rankings:
                repo_id = str(rank.repository_id)
                meta = cls._get_team_metadata(session, repo_id)
                team_name = meta.get("team", "Unknown")
                leader = meta.get("leader", "—")
                total_bonus = sum(rank.pillar_bonuses.values())
                # Recalculate technical score to /20
                technical_20 = (rank.total_adjusted / MAX_RAW_SCORE) * FINAL_SCALE
                lines.append(
                    f"| {rank.final_position} "
                    f"| **{team_name}** "
                    f"| {technical_20:.2f} "
                    f"| {rank.total_absolute:.1f} "
                    f"| {total_bonus:+.3f} "
                    f"| {leader} |"
                )

        lines.append("")

        # ── Per-Team Pillar Breakdown ─────────────────────────
        lines.append("## Per-Team Pillar Breakdown")
        lines.append("")
        lines.append("Scores are 0–100 per pillar. Adjusted = Raw × (1 + Relative Bonus).")
        lines.append("")

        if session.rankings:
            # Build header with all present pillars
            all_pillars: list[str] = []
            for repo_id, repo_state in session.repositories.items():
                ps = repo_state.get("pillar_scores", {}) if isinstance(repo_state, dict) else getattr(repo_state, "pillar_scores", {})
                for p in ps:
                    if p not in all_pillars:
                        all_pillars.append(p)
            all_pillars = sorted(all_pillars)

            header = "| Team |" + "".join(f" {p.title()} |" for p in all_pillars) + " **Total (adj)** | **Score /20** |"
            sep = "| --- |" + " --- |" * len(all_pillars) + " --- | --- |"
            lines.append(header)
            lines.append(sep)

            for rank in session.rankings:
                repo_id = str(rank.repository_id)
                meta = cls._get_team_metadata(session, repo_id)
                team_name = meta.get("team", "Unknown")
                repo_state = session.repositories.get(repo_id, {})
                pillar_scores = repo_state.get("pillar_scores", {}) if isinstance(repo_state, dict) else getattr(repo_state, "pillar_scores", {})

                row = f"| **{team_name}** |"
                for pillar in all_pillars:
                    score_obj = pillar_scores.get(pillar, {})
                    if isinstance(score_obj, dict):
                        adj = float(score_obj.get("adjusted", score_obj.get("absolute", 0.0)))
                        raw = float(score_obj.get("absolute", 0.0))
                        bonus = float(score_obj.get("relative_bonus", 0.0))
                    else:
                        adj = float(getattr(score_obj, "adjusted", getattr(score_obj, "absolute", 0.0)))
                        raw = float(getattr(score_obj, "absolute", 0.0))
                        bonus = float(getattr(score_obj, "relative_bonus", 0.0))
                    bonus_str = f" ({bonus*100:+.1f}%)" if bonus != 0.0 else ""
                    row += f" {adj:.1f}{bonus_str} |"

                technical_20 = (rank.total_adjusted / MAX_RAW_SCORE) * FINAL_SCALE
                row += f" {rank.total_adjusted:.1f} | **{technical_20:.2f}** |"
                lines.append(row)

        lines.append("")

        # ── Pillar Statistics ────────────────────────────────
        lines.append("## Pillar Statistics (Across All Teams)")
        lines.append("")

        if not session.statistics:
            lines.append("*No statistics available.*")
        else:
            lines.append("| Pillar | Mean | Median | MAD | Spread? |")
            lines.append("| --- | --- | --- | --- | --- |")
            for pillar, stats in sorted(session.statistics.items()):
                if isinstance(stats, dict):
                    mean = float(stats.get("mean", 0.0))
                    median = float(stats.get("median", 0.0))
                    mad = float(stats.get("mad", 0.0))
                    spread = bool(stats.get("spread_detected", False))
                else:
                    mean = float(getattr(stats, "mean", 0.0))
                    median = float(getattr(stats, "median", 0.0))
                    mad = float(getattr(stats, "mad", 0.0))
                    spread = bool(getattr(stats, "spread_detected", False))
                lines.append(
                    f"| {pillar.title()} | {mean:.1f} | {median:.1f} | {mad:.1f} | {'Yes' if spread else 'No'} |"
                )

        lines.append("")
        lines.append("---")
        lines.append("*Report generated by Heimdall — Engineering Audit Platform*")

        return "\n".join(lines)

    # ─────────────────────────────────────────────────────────
    # Legacy compatibility
    # ─────────────────────────────────────────────────────────

    @classmethod
    def generate_markdown(cls, session: AuditSession) -> str:
        return cls.generate_final_report(session)

    @classmethod
    def generate_json(cls, session: AuditSession) -> str:
        return json.dumps(session.to_debug_json(), indent=2)

    @classmethod
    def generate_html(cls, session: AuditSession) -> str:
        try:
            import jinja2
        except ImportError:
            return "<html><body><p>HTML report requires jinja2.</p></body></html>"

        template_dir = cls._get_template_dir()
        if not template_dir.exists():
            return "<html><body><p>HTML template not found.</p></body></html>"

        env = jinja2.Environment(loader=jinja2.FileSystemLoader(str(template_dir)))
        template = env.get_template("report.html.j2")

        rankings_data = []
        for rank in session.rankings:
            repo_id = str(rank.repository_id)
            meta = cls._get_team_metadata(session, repo_id)
            rankings_data.append(
                {
                    "final_position": rank.final_position,
                    "repo_name": meta.get("team", repo_id[:8]),
                    "technical_score": round((rank.total_adjusted / MAX_RAW_SCORE) * FINAL_SCALE, 2),
                    "total_absolute": rank.total_absolute,
                    "total_bonus": sum(rank.pillar_bonuses.values()),
                }
            )

        stats_data = {}
        for pillar, stats in session.statistics.items():
            if isinstance(stats, dict):
                stats_data[pillar] = stats
            else:
                stats_data[pillar] = {
                    "mean": getattr(stats, "mean", 0.0),
                    "median": getattr(stats, "median", 0.0),
                    "mad": getattr(stats, "mad", 0.0),
                }

        return template.render(
            session_id=str(session.session_id)[:8],
            mode=session.mode.value,
            profile=session.profile,
            duration_s=session.duration_s,
            repo_count=len(session.repositories),
            rankings=rankings_data,
            statistics=stats_data,
        )

    @classmethod
    def generate_csv(cls, session: AuditSession) -> str:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Position",
                "Team",
                "Leader",
                "Pillar",
                "Raw Score (0-100)",
                "Weight",
                "Relative Bonus",
                "Adjusted Score",
                "Technical Score (/20)",
            ]
        )

        if not session.rankings:
            writer.writerow(["No rankings available."])
            return output.getvalue()

        for rank in session.rankings:
            repo_id = str(rank.repository_id)
            meta = cls._get_team_metadata(session, repo_id)
            team_name = meta.get("team", repo_id[:8])
            leader = meta.get("leader", "")
            repo_state = session.repositories.get(repo_id, {})
            pillar_scores = (
                repo_state.get("pillar_scores", {})
                if isinstance(repo_state, dict)
                else getattr(repo_state, "pillar_scores", {})
            )
            technical_20 = round((rank.total_adjusted / MAX_RAW_SCORE) * FINAL_SCALE, 2)

            if isinstance(pillar_scores, dict) and pillar_scores:
                for pillar_name, score_obj in sorted(pillar_scores.items()):
                    if isinstance(score_obj, dict):
                        writer.writerow(
                            [
                                rank.final_position,
                                team_name,
                                leader,
                                pillar_name,
                                score_obj.get("absolute", ""),
                                score_obj.get("weight", ""),
                                score_obj.get("relative_bonus", ""),
                                score_obj.get("adjusted", ""),
                                technical_20,
                            ]
                        )
                    else:
                        writer.writerow(
                            [
                                rank.final_position,
                                team_name,
                                leader,
                                pillar_name,
                                getattr(score_obj, "absolute", ""),
                                getattr(score_obj, "weight", ""),
                                getattr(score_obj, "relative_bonus", ""),
                                getattr(score_obj, "adjusted", ""),
                                technical_20,
                            ]
                        )
            else:
                writer.writerow([rank.final_position, team_name, leader, "", "", "", "", "", technical_20])

        return output.getvalue()

    @classmethod
    def print_leaderboard(cls, session: AuditSession) -> None:
        """Print a color-coded leaderboard to the terminal using rich."""
        try:
            from rich import box as rich_box
            from rich.console import Console
            from rich.table import Table
        except ImportError:
            return

        if not session.rankings:
            return

        console = Console()
        table = Table(title="Heimdall Audit Leaderboard", box=rich_box.ROUNDED)
        table.add_column("#", justify="center", style="cyan")
        table.add_column("Team", style="white")
        table.add_column("Score /20", justify="right", style="green")
        table.add_column("Base (0-700)", justify="right", style="blue")
        table.add_column("Bonus", justify="right", style="yellow")
        table.add_column("Leader", style="dim")

        for rank in session.rankings:
            repo_id = str(rank.repository_id)
            meta = cls._get_team_metadata(session, repo_id)
            team_name = meta.get("team", repo_id[:8])
            leader = meta.get("leader", "—")
            total_bonus = sum(rank.pillar_bonuses.values())
            technical_20 = (rank.total_adjusted / MAX_RAW_SCORE) * FINAL_SCALE
            pos = rank.final_position or 0
            pos_style = (
                "bold yellow"
                if pos == 1
                else ("bold white" if pos == 2 else "bold" if pos == 3 else "")
            )
            table.add_row(
                str(pos),
                team_name,
                f"{technical_20:.2f}",
                f"{rank.total_absolute:.1f}",
                f"{total_bonus:+.3f}",
                leader,
                style=pos_style if pos <= 3 else None,
            )

        console.print(table)

    # ─────────────────────────────────────────────────────────
    # Helpers
    # ─────────────────────────────────────────────────────────

    @staticmethod
    def _get_team_metadata(session: AuditSession, repo_id: str) -> dict:
        """Return team metadata dict for a given repo_id."""
        repo_state = session.repositories.get(repo_id, {})
        meta: dict = {}

        if isinstance(repo_state, dict):
            repo = repo_state.get("repository", {})
            if isinstance(repo, dict):
                source_uri = repo.get("source_uri", "")
                raw_meta = repo.get("metadata", {})
            else:
                source_uri = getattr(repo, "source_uri", "")
                raw_meta = getattr(repo, "metadata", {})
        else:
            repo = getattr(repo_state, "repository", None)
            source_uri = getattr(repo, "source_uri", "") if repo else ""
            raw_meta = getattr(repo, "metadata", {}) if repo else {}

        if isinstance(raw_meta, dict):
            meta.update(raw_meta)
        meta.setdefault("source_uri", source_uri)
        meta.setdefault("team", source_uri.rsplit("/", 1)[-1].removesuffix(".git") if source_uri else repo_id[:8])
        return meta

    # Keep legacy method for backward compatibility
    @staticmethod
    def _get_repo_name(session: AuditSession, rank: RankingResult) -> str:
        repo_id = str(rank.repository_id)
        meta = ReportGenerator._get_team_metadata(session, repo_id)
        return cast(str, meta.get("team", repo_id[:8]))
