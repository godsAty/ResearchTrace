"""Comparison Service for comparing multiple runs.

Provides structured comparison of commands, Git state, environment,
metrics, files, artifacts, and metadata.
"""
from __future__ import annotations

import json
from typing import Any

from researchtrace.domain.models import Run
from researchtrace.services.comparison_dto import (
    ComparisonResponse,
    DiffItem,
    ScalarMetricDiff,
    MetricSeriesDiff,
    AlignedMetricPoint,
    RunComparisonSummary,
    FinalSelectionInfo,
    SCHEMA_VERSION,
)
from researchtrace.services.metric_selection import select_final_point
from researchtrace.storage.repositories import (
    MetricPointRepository,
    MetricSeriesRepository,
)


class ComparisonService:
    """Compares multiple runs using shared structured output."""

    def __init__(self, session: object) -> None:
        self._session = session
        self.series_repo = MetricSeriesRepository(session)
        self.point_repo = MetricPointRepository(session)

    def compare(self, runs: list[Run]) -> ComparisonResponse:
        """Build a structured comparison of 2-4 runs."""
        warnings: list[str] = []

        run_summaries = []
        for r in runs:
            run_summaries.append(RunComparisonSummary(
                id=r.id,
                name=r.name,
                status=r.status,
                command=r.display_command,
                duration_ms=r.duration_ms,
                exit_code=r.exit_code,
                started_at=str(r.started_at) if r.started_at else None,
            ))

        command_diff = self._compare_commands(runs)
        git_diff = self._compare_git(runs)
        environment_diff = self._compare_environment(runs)
        resource_diff = self._compare_resources(runs)
        scalar_metric_diff = self._compare_scalar_metrics(runs)
        series_diff = self._compare_metric_series(runs)
        conflict_diff = self._compare_conflicts(runs)
        file_diff = self._compare_file_changes(runs)
        artifact_diff = self._compare_artifacts(runs)
        privacy_diff = self._compare_privacy(runs)
        notes_tags_diff = self._compare_notes_tags(runs)
        lineage_diff = self._build_lineage(runs)
        research_decision_diff = self._compare_research_decisions(runs)

        if not series_diff:
            warnings.append("No metric series found for comparison")
        if not scalar_metric_diff:
            warnings.append("No scalar metrics found for comparison")

        return ComparisonResponse(
            schema_version=SCHEMA_VERSION,
            runs=run_summaries,
            command_diff=command_diff,
            git_diff=git_diff,
            environment_diff=environment_diff,
            resource_diff=resource_diff,
            scalar_metric_diff=scalar_metric_diff,
            series_diff=series_diff,
            conflict_diff=conflict_diff,
            file_diff=file_diff,
            artifact_diff=artifact_diff,
            privacy_diff=privacy_diff,
            notes_tags_diff=notes_tags_diff,
            lineage_diff=lineage_diff,
            research_decision_diff=research_decision_diff,
            warnings=warnings,
        )

    def _compare_commands(self, runs: list[Run]) -> DiffItem:
        commands = {r.id[:8]: r.display_command or "" for r in runs}
        unique = set(commands.values())
        return DiffItem(
            status="same" if len(unique) <= 1 else "changed",
            left=commands,
            details="Commands identical" if len(unique) <= 1 else f"{len(unique)} different commands",
        )

    def _compare_git(self, runs: list[Run]) -> DiffItem:
        states = {}
        for r in runs:
            gs = r.git_snapshot
            if gs:
                states[r.id[:8]] = {
                    "branch": gs.branch,
                    "commit": gs.commit_sha[:12] if gs.commit_sha else None,
                    "dirty": gs.repository_dirty,
                }
        branches = set(s.get("branch") for s in states.values() if s.get("branch"))
        commits = set(s.get("commit") for s in states.values() if s.get("commit"))
        return DiffItem(
            status="same" if len(branches) <= 1 and len(commits) <= 1 else "changed",
            left=states,
            details="Dirty" if any(s.get("dirty") for s in states.values()) else None,
        )

    def _compare_environment(self, runs: list[Run]) -> DiffItem:
        envs = {}
        for r in runs:
            es = r.environment_snapshot
            envs[r.id[:8]] = {
                "python_version": es.python_version if es else None,
                "platform": es.platform if es else None,
            }
        py_versions = set(e.get("python_version") for e in envs.values() if e.get("python_version"))
        platforms = set(e.get("platform") for e in envs.values() if e.get("platform"))
        return DiffItem(
            status="same" if len(py_versions) <= 1 and len(platforms) <= 1 else "changed",
            left=envs,
        )

    def _compare_resources(self, runs: list[Run]) -> DiffItem:
        resources = {}
        for r in runs:
            res = None
            if r.resource_summary:
                try:
                    res = json.loads(r.resource_summary)
                except (json.JSONDecodeError, TypeError):
                    pass
            resources[r.id[:8]] = res

        # Check if all resources are identical
        values = [json.dumps(v, sort_keys=True) if v else "null" for v in resources.values()]
        all_same = len(set(values)) <= 1
        return DiffItem(
            status="same" if all_same else "changed",
            left=resources,
        )

    def _compare_scalar_metrics(self, runs: list[Run]) -> list[ScalarMetricDiff]:
        run_data = {}
        for r in runs:
            series_list = self.series_repo.get_for_run(r.id)
            metrics = {}
            for s in series_list:
                points = self.point_repo.get_for_series(s.id)
                if not points:
                    continue
                key = f"{s.name}|{s.unit or ''}|{s.direction or ''}|{s.value_type}"
                point_dicts = [
                    {"step": p.step, "epoch": p.epoch, "sequence": p.sequence,
                     "numeric_value": p.numeric_value, "text_value": p.text_value,
                     "conflict_status": p.conflict_status,
                     "recorded_at": str(p.recorded_at) if p.recorded_at else None}
                    for p in points
                ]
                sel = select_final_point(point_dicts, name=s.name)
                if sel.final_value is not None:
                    metrics[key] = sel.final_value
            run_data[r.id[:8]] = metrics

        all_keys = set()
        for m in run_data.values():
            all_keys.update(m.keys())

        result = []
        for key in sorted(all_keys):
            values = {rid: m[key] for rid, m in run_data.items() if key in m}
            name = key.split("|")[0]
            if len(values) >= 2:
                nums = list(values.values())
                delta = round(max(nums) - min(nums), 6)
                result.append(ScalarMetricDiff(
                    name=name, key=key,
                    left_value=nums[0], right_value=nums[1], delta=delta,
                    status="same" if delta == 0 else "changed",
                ))
            elif len(values) == 1:
                rid, val = list(values.items())[0]
                result.append(ScalarMetricDiff(
                    name=name, key=key,
                    left_value=val, status="left_only" if rid == list(run_data.keys())[0] else "right_only",
                ))
        return result

    def _compare_metric_series(self, runs: list[Run]) -> list[MetricSeriesDiff]:
        """Compare metric series with real alignment."""
        run_series_data = {}
        for r in runs:
            series_list = self.series_repo.get_for_run(r.id)
            series_map = {}
            for s in series_list:
                key = f"{s.name}|{s.unit or ''}|{s.direction or ''}|{s.value_type}"
                points = [
                    {"step": p.step, "epoch": p.epoch, "sequence": p.sequence,
                     "numeric_value": p.numeric_value, "text_value": p.text_value,
                     "conflict_status": p.conflict_status,
                     "recorded_at": str(p.recorded_at) if p.recorded_at else None,
                     "evidence_count": len(p.evidence) if hasattr(p, 'evidence') and p.evidence else 1}
                    for p in (s.points if hasattr(s, 'points') and s.points else self.point_repo.get_for_series(s.id))
                ]
                selection = select_final_point(points, name=s.name)
                series_map[key] = {"points": points, "selection": selection, "name": s.name, "unit": s.unit, "direction": s.direction, "value_type": s.value_type}
            run_series_data[r.id[:8]] = series_map

        all_keys = set()
        for sm in run_series_data.values():
            all_keys.update(sm.keys())

        result = []
        run_ids = list(run_series_data.keys())
        for key in sorted(all_keys):
            name = key.split("|")[0]
            unit = key.split("|")[1] if len(key.split("|")) > 1 else None
            direction = key.split("|")[2] if len(key.split("|")) > 2 else None

            # Get data from each run
            per_run = {}
            for rid in run_ids:
                if key in run_series_data[rid]:
                    per_run[rid] = run_series_data[rid][key]

            # Build aligned points
            aligned_points = []
            left_only = []
            right_only = []

            if len(per_run) >= 2:
                rids = list(per_run.keys())
                left_data = per_run.get(rids[0], {})
                right_data = per_run.get(rids[1], {}) if len(rids) > 1 else {}

                left_points = left_data.get("points", [])
                right_points = right_data.get("points", [])

                # Build position maps
                def point_key(p):
                    return (p.get("step"), p.get("epoch"))

                left_by_pos = {point_key(p): p for p in left_points}
                right_by_pos = {point_key(p): p for p in right_points}

                all_positions = set(left_by_pos.keys()) | set(right_by_pos.keys())

                for pos in sorted(all_positions, key=lambda x: (x[0] if x[0] is not None else 999999, x[1] if x[1] is not None else 999999)):
                    left_p = left_by_pos.get(pos)
                    right_p = right_by_pos.get(pos)

                    if left_p and right_p:
                        left_val = left_p.get("numeric_value")
                        right_val = right_p.get("numeric_value")
                        delta = None
                        if left_val is not None and right_val is not None:
                            delta = round(right_val - left_val, 6)

                        status = "same"
                        if delta is not None and delta != 0:
                            status = "changed"
                        elif left_val is not None and right_val is None:
                            status = "left_only"
                        elif right_val is not None and left_val is None:
                            status = "right_only"

                        aligned_points.append(AlignedMetricPoint(
                            step=pos[0], epoch=pos[1],
                            left_value=left_val, right_value=right_val, delta=delta,
                            left_conflict=left_p.get("conflict_status") == "conflicting",
                            right_conflict=right_p.get("conflict_status") == "conflicting",
                            left_evidence_count=left_p.get("evidence_count", 1),
                            right_evidence_count=right_p.get("evidence_count", 1),
                            status=status,
                        ))
                    elif left_p and not right_p:
                        left_only.append({"step": left_p.get("step"), "epoch": left_p.get("epoch"), "value": left_p.get("numeric_value")})
                    elif right_p and not left_p:
                        right_only.append({"step": right_p.get("step"), "epoch": right_p.get("epoch"), "value": right_p.get("numeric_value")})

            # Build final selections
            left_sel = None
            right_sel = None
            if len(per_run) >= 1:
                rids = list(per_run.keys())
                left_sel_data = per_run.get(rids[0], {}).get("selection")
                if left_sel_data:
                    left_sel = FinalSelectionInfo(
                        name=name,
                        final_status="conflicting" if left_sel_data.has_conflicts else "resolved",
                        final_value=left_sel_data.final_value,
                        final_step=left_sel_data.final_step,
                        final_epoch=left_sel_data.final_epoch,
                        selection_reason=left_sel_data.selection_reason,
                        has_conflicts=left_sel_data.has_conflicts,
                    )
                if len(rids) > 1:
                    right_sel_data = per_run.get(rids[1], {}).get("selection")
                    if right_sel_data:
                        right_sel = FinalSelectionInfo(
                            name=name,
                            final_status="conflicting" if right_sel_data.has_conflicts else "resolved",
                            final_value=right_sel_data.final_value,
                            final_step=right_sel_data.final_step,
                            final_epoch=right_sel_data.final_epoch,
                            selection_reason=right_sel_data.selection_reason,
                            has_conflicts=right_sel_data.has_conflicts,
                        )

            has_conflicts = any(p.left_conflict or p.right_conflict for p in aligned_points)

            result.append(MetricSeriesDiff(
                name=name,
                key=key,
                unit=unit or None,
                direction=direction or None,
                left_selection=left_sel,
                right_selection=right_sel,
                aligned_points=aligned_points,
                left_only_points=left_only,
                right_only_points=right_only,
                has_conflicts=has_conflicts,
            ))

        return result

    def _compare_conflicts(self, runs: list[Run]) -> list[dict[str, Any]]:
        """Compare conflict states across runs."""
        result = []
        for r in runs:
            series_list = self.series_repo.get_for_run(r.id)
            for s in series_list:
                points = self.point_repo.get_for_series(s.id)
                conflicting = [p for p in points if p.conflict_status == "conflicting"]
                if conflicting:
                    result.append({
                        "run_id": r.id[:8],
                        "metric": s.name,
                        "conflict_count": len(conflicting),
                        "positions": [{"step": p.step, "epoch": p.epoch} for p in conflicting],
                    })
        return result

    def _compare_file_changes(self, runs: list[Run]) -> list[DiffItem]:
        """Compare file changes with real diff semantics."""
        from researchtrace.storage.repositories import FileChangeRepository
        fc_repo = FileChangeRepository(self._session)

        run_files = {}
        for r in runs:
            changes = fc_repo.get_for_run(r.id)
            run_files[r.id[:8]] = {fc.relative_path: fc.change_type for fc in changes}

        if len(run_files) < 2:
            return []

        rids = list(run_files.keys())
        left = run_files[rids[0]]
        right = run_files[rids[1]]

        all_paths = set(left.keys()) | set(right.keys())
        items = []
        for path in sorted(all_paths):
            l = left.get(path)
            r = right.get(path)
            if l and r:
                status = "same" if l == r else "changed"
            elif l:
                status = "removed"
            else:
                status = "added"
            items.append(DiffItem(
                status=status,
                left={"path": path, "change_type": l} if l else None,
                right={"path": path, "change_type": r} if r else None,
            ))
        return items

    def _compare_artifacts(self, runs: list[Run]) -> list[DiffItem]:
        """Compare artifacts with real diff semantics."""
        from researchtrace.storage.repositories import ArtifactRepository
        art_repo = ArtifactRepository(self._session)

        run_arts = {}
        for r in runs:
            artifacts = art_repo.get_for_run(r.id)
            run_arts[r.id[:8]] = {
                art.original_relative_path: {"kind": art.artifact_kind, "size": art.size_bytes, "policy": art.policy_decision}
                for _, art in artifacts
            }

        if len(run_arts) < 2:
            return []

        rids = list(run_arts.keys())
        left = run_arts[rids[0]]
        right = run_arts[rids[1]]

        all_paths = set(left.keys()) | set(right.keys())
        items = []
        for path in sorted(all_paths):
            l = left.get(path)
            r = right.get(path)
            if l and r:
                status = "same" if l == r else "changed"
            elif l:
                status = "removed"
            else:
                status = "added"
            items.append(DiffItem(
                status=status,
                left={"path": path, **l} if l else None,
                right={"path": path, **r} if r else None,
            ))
        return items

    def _compare_privacy(self, runs: list[Run]) -> list[DiffItem]:
        """Compare privacy decisions with real diff."""
        from researchtrace.storage.repositories import ArtifactRepository
        art_repo = ArtifactRepository(self._session)

        run_privacy = {}
        for r in runs:
            artifacts = art_repo.get_for_run(r.id)
            run_privacy[r.id[:8]] = {
                art.original_relative_path: {
                    "classification": art.classification,
                    "scan_status": art.scan_status,
                    "policy_decision": art.policy_decision,
                }
                for _, art in artifacts
            }

        if len(run_privacy) < 2:
            return []

        rids = list(run_privacy.keys())
        left = run_privacy[rids[0]]
        right = run_privacy[rids[1]]

        all_paths = set(left.keys()) | set(right.keys())
        items = []
        for path in sorted(all_paths):
            l = left.get(path)
            r = right.get(path)
            if l and r:
                status = "same" if l == r else "changed"
            elif l:
                status = "removed"
            else:
                status = "added"
            items.append(DiffItem(
                status=status,
                left={"path": path, **l} if l else None,
                right={"path": path, **r} if r else None,
            ))
        return items

    def _compare_notes_tags(self, runs: list[Run]) -> list[DiffItem]:
        """Compare notes and tags with real diff."""
        from researchtrace.storage.repositories import NoteRepository, TagRepository
        note_repo = NoteRepository(self._session)
        tag_repo = TagRepository(self._session)

        run_notes_tags = {}
        for r in runs:
            notes = note_repo.get_for_run(r.id)
            tags = tag_repo.get_for_run(r)
            run_notes_tags[r.id[:8]] = {
                "note_count": len(notes),
                "tag_names": sorted([t.name for t in tags]),
            }

        if len(run_notes_tags) < 2:
            return []

        rids = list(run_notes_tags.keys())
        left = run_notes_tags[rids[0]]
        right = run_notes_tags[rids[1]]

        status = "same" if left == right else "changed"
        return [DiffItem(status=status, left=left, right=right)]

    def _compare_research_decisions(self, runs: list[Run]) -> list[DiffItem]:
        """Compare research decisions linked to runs."""
        from researchtrace.storage.research_repository import ResearchDecisionRepository
        try:
            decision_repo = ResearchDecisionRepository(self._session)
            all_decisions = decision_repo.get_all()
            items = []
            run_ids = {r.id for r in runs}
            for d in all_decisions:
                linked_run_ids = {e.run_id for e in d.evidence_links} if hasattr(d, 'evidence_links') and d.evidence_links else set()
                if linked_run_ids & run_ids:
                    items.append(DiffItem(
                        status="same",
                        left={
                            "decision_id": d.id,
                            "question": d.question,
                            "decision": d.decision,
                            "status": d.status,
                            "linked_runs": list(linked_run_ids & run_ids),
                        },
                    ))
            return items
        except Exception:
            return []

    def _build_lineage(self, runs: list[Run]) -> DiffItem:
        """Build lineage information."""
        lineage = []
        for r in runs:
            lineage.append({
                "run_id": r.id,
                "parent_run_id": r.parent_run_id,
                "replay_of_run_id": r.replay_of_run_id,
            })
        parents = set(ld.get("parent_run_id") for ld in lineage if ld.get("parent_run_id"))
        return DiffItem(
            status="same" if len(parents) <= 1 else "changed",
            left=lineage,
        )
