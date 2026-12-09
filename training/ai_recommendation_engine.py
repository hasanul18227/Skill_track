"""
SkillTrack-Z: AI-Driven Corporate Training Companion
Module: AI Skill-Gap & Personalized Recommendation Engine (FR004)
Course: SE331 Software Engineering Design Capstone Project
Group-03: Hasanul Islam Sohan (232-35-583), Tanvir Hossain (232-35-118), Shumaiya Shemu (232-35-695)
"""

from dataclasses import dataclass, field
from typing import List, Dict
import math


@dataclass
class EmployeeProfile:
    username: str
    name: str
    role_title: str
    current_stage: str  # Beginner, Intermediate, Advanced
    completed_modules: List[str] = field(default_factory=list)
    skill_scores: Dict[str, int] = field(default_factory=dict)  # e.g. {"Python": 65, "SQL": 50, "Spring Boot": 80}
    target_skills: Dict[str, int] = field(default_factory=dict) # e.g. {"Python": 90, "SQL": 85, "Spring Boot": 85}


@dataclass
class TrainingModule:
    module_id: str
    title: str
    level: str
    tags: List[str]
    avg_rating: float
    popularity_score: float


class SkillTrackAIEngine:
    """
    Hybrid Content-Based & Skill-Gap Recommendation Engine.
    Follows Sequence Diagram 4.3.5 & Activity Diagram 4.2.4:
    1. Checks if employee training history & skill data exist.
    2. Calculates skill gap deltas between target role competencies and current quiz scores.
    3. Ranks candidate modules by weighted relevance score.
    4. Falls back to popular beginner modules if user has no history (Alternative Flow).
    """

    LEVEL_WEIGHTS = {"Beginner": 1, "Intermediate": 2, "Advanced": 3}

    def __init__(self, modules: List[TrainingModule]):
        self.modules = modules

    def compute_skill_gaps(self, employee: EmployeeProfile) -> Dict[str, int]:
        gaps = {}
        for skill, target_val in employee.target_skills.items():
            current_val = employee.skill_scores.get(skill, 0)
            if target_val > current_val:
                gaps[skill] = target_val - current_val
        return dict(sorted(gaps.items(), key=lambda item: item[1], reverse=True))

    def recommend(self, employee: EmployeeProfile, top_k: int = 3) -> List[Dict]:
        # Alternative Flow: If no training history exists, suggest default popular beginner modules
        if not employee.completed_modules and not employee.skill_scores:
            fallback = sorted(
                [m for m in self.modules if m.level == "Beginner"],
                key=lambda x: x.popularity_score,
                reverse=True
            )[:top_k]
            return [
                {
                    "module_id": m.module_id,
                    "title": m.title,
                    "level": m.level,
                    "confidence_score": round(m.popularity_score, 1),
                    "reason": "Default Beginner onboarding module (No prior training history detected)."
                }
                for m in fallback
            ]

        gaps = self.compute_skill_gaps(employee)
        emp_stage_num = self.LEVEL_WEIGHTS.get(employee.current_stage, 1)
        recommendations = []

        for mod in self.modules:
            if mod.module_id in employee.completed_modules:
                continue

            # Calculate skill-gap overlap
            matched_gaps = [
                f"{tag} (-{gaps[tag]}% gap)"
                for tag in mod.tags
                if tag in gaps
            ]
            gap_score = sum(gaps.get(tag, 10) for tag in mod.tags)

            # Stage progression alignment
            mod_stage_num = self.LEVEL_WEIGHTS.get(mod.level, 1)
            stage_affinity = 25.0 if mod_stage_num in (emp_stage_num, emp_stage_num + 1) else 10.0

            # Quality & engagement boost
            quality_boost = mod.avg_rating * 4.0

            raw_score = min(99.4, 45.0 + (gap_score * 0.65) + stage_affinity + (quality_boost * 0.4))

            reason = (
                f"Addresses skill gaps in {', '.join(matched_gaps)} for your {employee.current_stage} milestone path."
                if matched_gaps
                else f"Recommended to advance from {employee.current_stage} level with {mod.avg_rating}/5 peer rating."
            )

            recommendations.append({
                "module_id": mod.module_id,
                "title": mod.title,
                "level": mod.level,
                "confidence_score": round(raw_score, 1),
                "reason": reason
            })

        recommendations.sort(key=lambda x: x["confidence_score"], reverse=True)
        return recommendations[:top_k]


if __name__ == "__main__":
    catalog = [
        TrainingModule("M101", "Spring Boot & Microservices Architecture", "Intermediate", ["Spring Boot", "Microservices", "REST API"], 4.9, 95.0),
        TrainingModule("M102", "Applied AI & RAG Pipelines in Python", "Advanced", ["Python", "AI/ML", "RAG"], 4.8, 92.0),
        TrainingModule("M103", "PostgreSQL Indexing & Query Optimization", "Beginner", ["SQL", "PostgreSQL", "Database"], 4.7, 89.0),
        TrainingModule("M104", "Agile Scrum & Corporate DevOps Culture", "Beginner", ["Agile", "DevOps", "CI/CD"], 4.6, 88.0),
    ]

    sohan = EmployeeProfile(
        username="sohan",
        name="Hasanul Islam Sohan",
        role_title="Software Engineer",
        current_stage="Intermediate",
        completed_modules=["M101"],
        skill_scores={"Spring Boot": 85, "Python": 60, "AI/ML": 52, "SQL": 58, "DevOps": 65},
        target_skills={"Spring Boot": 90, "Python": 90, "AI/ML": 88, "SQL": 85, "DevOps": 80}
    )

    engine = SkillTrackAIEngine(catalog)
    print("=== SkillTrack-Z AI Recommendation Engine Verification ===")
    print(f"Employee: {sohan.name} ({sohan.current_stage})")
    print("Detected Skill Gaps:", engine.compute_skill_gaps(sohan))
    for idx, rec in enumerate(engine.recommend(sohan), 1):
        print(f"{idx}. [{rec['module_id']}] {rec['title']} ({rec['level']}) - Match: {rec['confidence_score']}%")
        print(f"   Reason: {rec['reason']}")
