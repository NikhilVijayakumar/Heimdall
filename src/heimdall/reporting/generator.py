import json
from heimdall.models.session import AuditSession


class ReportGenerator:
    """Generates human-readable and machine-readable reports from an AuditSession."""
    
    @classmethod
    def generate_all(cls, session: AuditSession) -> None:
        """
        Generates all configured reports and stores them in session.reports.
        """
        session.reports["json"] = cls.generate_json(session)
        session.reports["markdown"] = cls.generate_markdown(session)
        
    @classmethod
    def generate_json(cls, session: AuditSession) -> str:
        """
        Generates a JSON representation of the session, excluding verbose or internal fields.
        """
        return json.dumps(session.to_debug_json(), indent=2)

    @classmethod
    def generate_markdown(cls, session: AuditSession) -> str:
        """
        Generates a markdown leaderboard and summary of the session.
        """
        lines = []
        lines.append(f"# Heimdall Audit Report")
        lines.append(f"**Session ID:** `{session.session_id}`")
        lines.append(f"**Mode:** {session.mode.value}")
        lines.append(f"**Profile:** {session.profile}")
        lines.append(f"**Duration:** {session.duration_s:.2f}s")
        lines.append(f"**Total Teams Evaluated:** {len(session.repositories)}")
        lines.append("")
        
        lines.append("## Leaderboard")
        lines.append("")
        
        if not session.rankings:
            lines.append("*No rankings available.*")
        else:
            lines.append("| Position | Repository | Technical Score | Base Score | Total Bonus |")
            lines.append("| --- | --- | --- | --- | --- |")
            
            for rank in session.rankings:
                # Find the repository name
                repo_id_str = str(rank.repository_id)
                repo_name = "Unknown"
                if repo_id_str in session.repositories:
                    repo_state = session.repositories[repo_id_str]
                    if isinstance(repo_state, dict):
                        repo = repo_state.get("repository", {})
                        if isinstance(repo, dict):
                            repo_name = repo.get("source_uri", repo_id_str)
                            # Use team name if available
                            metadata = repo.get("metadata", {})
                            if isinstance(metadata, dict):
                                repo_name = metadata.get("team", metadata.get("name", repo_name))
                        else:
                            repo_name = getattr(repo, "source_uri", repo_id_str)
                            metadata = getattr(repo, "metadata", {})
                            if isinstance(metadata, dict):
                                repo_name = metadata.get("team", metadata.get("name", repo_name))
                    else:
                        repo = getattr(repo_state, "repository", None)
                        if repo:
                            repo_name = getattr(repo, "source_uri", repo_id_str)
                            metadata = getattr(repo, "metadata", {})
                            if isinstance(metadata, dict):
                                repo_name = metadata.get("team", metadata.get("name", repo_name))
                            
                total_bonus = sum(rank.pillar_bonuses.values())
                
                lines.append(
                    f"| {rank.final_position} "
                    f"| {repo_name} "
                    f"| {rank.technical_score:.2f} "
                    f"| {rank.total_absolute:.2f} "
                    f"| {total_bonus:+.2f} |"
                )
                
        lines.append("")
        lines.append("## Pillar Statistics")
        lines.append("")
        
        if not session.statistics:
            lines.append("*No statistics available.*")
        else:
            for pillar, stats in session.statistics.items():
                if isinstance(stats, dict):
                    mean = stats.get("mean", 0.0)
                    median = stats.get("median", 0.0)
                    mad = stats.get("mad", 0.0)
                else:
                    mean = getattr(stats, "mean", 0.0)
                    median = getattr(stats, "median", 0.0)
                    mad = getattr(stats, "mad", 0.0)
                    
                lines.append(f"### {pillar.title()}")
                lines.append(f"- **Mean:** {mean:.2f}")
                lines.append(f"- **Median:** {median:.2f}")
                lines.append(f"- **MAD:** {mad:.2f}")
                lines.append("")
        
        return "\n".join(lines)
