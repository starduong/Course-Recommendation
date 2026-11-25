from __future__ import annotations

from collections import Counter

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import models as M
from app.services import interaction_service, profile_service, recommendation_service, search_service
from recsys.engine import split_list


def learner_dashboard(db: Session, user: M.User) -> dict:
    prof = profile_service.serialize(db, user)
    hist = interaction_service.my_courses(db, user.id)
    rec = recommendation_service.recommend(db, user, k=6, persist=False)
    # số khóa phù hợp = khóa chưa học và qua được bộ lọc tiên quyết
    n_suitable = rec["n_candidates"] - rec["n_filtered_prereq"]

    learned = [h for h in hist if h["status"] in M.LEARNED_STATUSES]
    rows = db.execute(select(M.Course.domain).join(M.Interaction, M.Interaction.course_id == M.Course.id)
                      .where(M.Interaction.user_id == user.id, M.Interaction.status.in_(M.LEARNED_STATUSES))).all()
    dom = Counter()
    for (d,) in rows:
        for x in split_list(d):
            dom[x] += 1
    know = prof["knowledge"]  # cùng nguồn với User Profile: ky_nang_dat_duoc của khóa đã học
    rec_skills = {x.lower() for it in rec["items"] for x in it["course"]["skills"]}
    n_saved = db.scalar(select(func.count()).select_from(M.SavedCourse).where(M.SavedCourse.user_id == user.id)) or 0
    n_search = db.scalar(select(func.count()).select_from(M.SearchLog).where(M.SearchLog.user_id == user.id)) or 0
    return {
        "profile": {k: prof[k] for k in ("field_of_study", "interests", "career_goal",
                                         "completeness", "missing_fields", "has_vector", "onboarding_completed")},
        "stats": {"suitable_courses": n_suitable, "history": len(learned),
                  "completed": sum(1 for h in hist if h["status"] == "completed"),
                  "in_progress": sum(1 for h in hist if h["status"] == "in_progress"),
                  "saved": n_saved, "searches": n_search},
        "recommendations": rec["items"],
        "cold_start": rec["cold_start"],
        "history_domains": [{"name": k, "count": v} for k, v in dom.most_common(8)],
        "skills_acquired": [{"name": x["name"], "count": x["n_courses"]} for x in know["skills"][:12]],
        "n_skills_acquired": know["n_skills"],
        "recommended_skill_count": len(rec_skills),
        "in_progress": [h for h in learned if h["status"] == "in_progress"][:5],
        "saved": interaction_service.saved(db, user.id)[:4],
        "recent_searches": search_service.recent(db, user.id, 5),
        "recent_activity": interaction_service.activity(db, user.id, 1, 8)["items"],
    }
