from __future__ import annotations

from collections import defaultdict
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from .analyzer import CriterionScore, HeuristicParticipationAnalyzer, UtteranceData
from .auth import authenticate, create_token, require_user
from .database import Base, SessionLocal, engine, get_db
from .llm import LlmInvalidOutput, LlmReport, LlmUnavailable, OllamaParticipationAnalyzer
from .models import AnalysisResult, Criterion, Discussion, Group, GroupMember, LlmAnalysis, Student, Utterance
from .schemas import (
    CriterionUpdate,
    DiscussionCreate,
    GroupCreate,
    LoginRequest,
    StudentCreate,
    TokenResponse,
    TranscriptImport,
    UtteranceCreate,
)

app = FastAPI(title="Participation Assessment Prototype", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DEFAULT_CRITERIA = [
    ("leadership", "Лидерство", "Инициирование и организация обсуждения.", 1.0),
    ("argumentation", "Аргументированность", "Использование причин, примеров и подтверждений.", 1.0),
    ("logic", "Логичность", "Структурированность и связность рассуждения.", 1.0),
    ("engagement", "Вовлечённость", "Интенсивность участия в обсуждении.", 1.0),
    ("interaction", "Взаимодействие", "Реакция на других участников и поддержка диалога.", 1.0),
]


AnalysisMethod = Literal["heuristic", "llm"]


def seed_criteria() -> None:
    with SessionLocal() as db:
        existing = set(db.scalars(select(Criterion.key)).all())
        for key, name, description, weight in DEFAULT_CRITERIA:
            if key not in existing:
                db.add(Criterion(key=key, name=name, description=description, weight=weight, active=True))
        db.commit()


@app.on_event("startup")
def startup() -> None:
    Base.metadata.create_all(bind=engine)
    seed_criteria()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest):
    if not authenticate(payload.username, payload.password):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return TokenResponse(access_token=create_token(payload.username))


@app.get("/api/criteria", dependencies=[Depends(require_user)])
def list_criteria(db: Session = Depends(get_db)):
    return db.scalars(select(Criterion).order_by(Criterion.id)).all()


@app.put("/api/criteria/{criterion_id}", dependencies=[Depends(require_user)])
def update_criterion(criterion_id: int, payload: CriterionUpdate, db: Session = Depends(get_db)):
    criterion = db.get(Criterion, criterion_id)
    if not criterion:
        raise HTTPException(status_code=404, detail="Criterion not found")
    if payload.weight is not None:
        criterion.weight = payload.weight
    if payload.active is not None:
        criterion.active = payload.active
    db.commit()
    db.refresh(criterion)
    return criterion


@app.get("/api/groups", dependencies=[Depends(require_user)])
def list_groups(db: Session = Depends(get_db)):
    groups = db.scalars(select(Group).order_by(Group.created_at.desc())).all()
    return [
        {
            "id": g.id,
            "name": g.name,
            "student_count": len(g.memberships),
            "discussion_count": len(g.discussions),
        }
        for g in groups
    ]


@app.post("/api/groups", dependencies=[Depends(require_user)])
def create_group(payload: GroupCreate, db: Session = Depends(get_db)):
    if db.scalar(select(Group).where(Group.name == payload.name)):
        raise HTTPException(status_code=409, detail="Group with this name already exists")
    group = Group(name=payload.name)
    db.add(group)
    db.commit()
    db.refresh(group)
    return {"id": group.id, "name": group.name}


@app.get("/api/groups/{group_id}", dependencies=[Depends(require_user)])
def get_group(group_id: int, db: Session = Depends(get_db)):
    group = db.get(Group, group_id)
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    return {
        "id": group.id,
        "name": group.name,
        "students": [
            {"id": m.student.id, "full_name": m.student.full_name, "external_id": m.student.external_id}
            for m in group.memberships
        ],
        "discussions": [
            {"id": d.id, "title": d.title, "topic": d.topic, "created_at": d.created_at}
            for d in group.discussions
        ],
    }


@app.post("/api/groups/{group_id}/students", dependencies=[Depends(require_user)])
def add_student(group_id: int, payload: StudentCreate, db: Session = Depends(get_db)):
    group = db.get(Group, group_id)
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")
    student = Student(full_name=payload.full_name, external_id=payload.external_id)
    db.add(student)
    db.flush()
    db.add(GroupMember(group_id=group.id, student_id=student.id))
    db.commit()
    db.refresh(student)
    return {"id": student.id, "full_name": student.full_name, "external_id": student.external_id}


@app.post("/api/discussions", dependencies=[Depends(require_user)])
def create_discussion(payload: DiscussionCreate, db: Session = Depends(get_db)):
    if not db.get(Group, payload.group_id):
        raise HTTPException(status_code=404, detail="Group not found")
    discussion = Discussion(group_id=payload.group_id, title=payload.title, topic=payload.topic)
    db.add(discussion)
    db.commit()
    db.refresh(discussion)
    return {"id": discussion.id, "group_id": discussion.group_id, "title": discussion.title, "topic": discussion.topic}


@app.get("/api/discussions/{discussion_id}", dependencies=[Depends(require_user)])
def get_discussion(discussion_id: int, db: Session = Depends(get_db)):
    discussion = db.get(Discussion, discussion_id)
    if not discussion:
        raise HTTPException(status_code=404, detail="Discussion not found")
    members = [m.student for m in discussion.group.memberships]
    utterances = db.scalars(
        select(Utterance).where(Utterance.discussion_id == discussion_id).order_by(Utterance.sequence_no, Utterance.id)
    ).all()
    return {
        "id": discussion.id,
        "title": discussion.title,
        "topic": discussion.topic,
        "group": {"id": discussion.group.id, "name": discussion.group.name},
        "students": [{"id": s.id, "full_name": s.full_name} for s in members],
        "utterances": [
            {"id": u.id, "student_id": u.student_id, "student_name": u.student.full_name, "text": u.text, "sequence_no": u.sequence_no}
            for u in utterances
        ],
    }


def lock_discussion(db: Session, discussion_id: int) -> Discussion:
    # Take a write lock before reading the discussion so SQLite also serializes writers.
    db.execute(
        update(Discussion)
        .where(Discussion.id == discussion_id)
        .values(group_id=Discussion.group_id)
    )
    discussion = db.get(Discussion, discussion_id)
    if not discussion:
        raise HTTPException(status_code=404, detail="Discussion not found")
    return discussion


def last_utterance_sequence(db: Session, discussion_id: int) -> int:
    return db.scalar(
        select(func.max(Utterance.sequence_no)).where(Utterance.discussion_id == discussion_id)
    ) or 0


def invalidate_results(db: Session, discussion_id: int) -> None:
    db.execute(delete(AnalysisResult).where(AnalysisResult.discussion_id == discussion_id))
    db.execute(delete(LlmAnalysis).where(LlmAnalysis.discussion_id == discussion_id))


@app.post("/api/discussions/{discussion_id}/utterances", dependencies=[Depends(require_user)])
def add_utterance(discussion_id: int, payload: UtteranceCreate, db: Session = Depends(get_db)):
    discussion = lock_discussion(db, discussion_id)
    valid_student = db.scalar(
        select(GroupMember).where(
            GroupMember.group_id == discussion.group_id,
            GroupMember.student_id == payload.student_id,
        )
    )
    if not valid_student:
        raise HTTPException(status_code=400, detail="Student is not a member of this group")
    utterance = Utterance(
        discussion_id=discussion_id,
        student_id=payload.student_id,
        text=payload.text,
        sequence_no=last_utterance_sequence(db, discussion_id) + 1,
    )
    db.add(utterance)
    invalidate_results(db, discussion_id)
    db.commit()
    db.refresh(utterance)
    return {"id": utterance.id, "student_id": utterance.student_id, "text": utterance.text, "sequence_no": utterance.sequence_no}


@app.post("/api/discussions/{discussion_id}/transcript/import", dependencies=[Depends(require_user)])
def import_transcript(discussion_id: int, payload: TranscriptImport, db: Session = Depends(get_db)):
    discussion = lock_discussion(db, discussion_id)
    member_ids = {member.student_id for member in discussion.group.memberships}
    for position, utterance in enumerate(payload.utterances, start=1):
        if utterance.student_id not in member_ids:
            raise HTTPException(
                status_code=400,
                detail=f"Участник с ID {utterance.student_id} (реплика № {position}) не входит в группу.",
            )

    next_sequence = last_utterance_sequence(db, discussion_id) + 1
    db.add_all(
        [
            Utterance(
                discussion_id=discussion_id,
                student_id=utterance.student_id,
                text=utterance.text,
                sequence_no=sequence,
            )
            for sequence, utterance in enumerate(payload.utterances, start=next_sequence)
        ]
    )
    invalidate_results(db, discussion_id)
    db.flush()
    updated_discussion = get_discussion(discussion_id, db)
    db.commit()
    return {"imported_count": len(payload.utterances), "discussion": updated_discussion}


def analysis_utterances(db: Session, discussion_id: int) -> list[UtteranceData]:
    rows = db.scalars(
        select(Utterance).where(Utterance.discussion_id == discussion_id).order_by(Utterance.sequence_no, Utterance.id)
    ).all()
    return [UtteranceData(student_id=row.student_id, text=row.text, utterance_id=row.id) for row in rows]


def analyze_with_llm(db: Session, discussion_id: int) -> dict:
    discussion = db.get(Discussion, discussion_id)
    if not discussion:
        raise HTTPException(status_code=404, detail="Discussion not found")
    title, topic = discussion.title, discussion.topic
    utterances = analysis_utterances(db, discussion_id)
    if not utterances:
        raise HTTPException(status_code=400, detail="Добавьте реплики перед анализом.")
    db.rollback()

    analyzer = OllamaParticipationAnalyzer()
    try:
        report = analyzer.analyze(title, topic, utterances)
    except LlmUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except LlmInvalidOutput as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    discussion = lock_discussion(db, discussion_id)
    if (discussion.title, discussion.topic) != (title, topic) or analysis_utterances(db, discussion_id) != utterances:
        raise HTTPException(status_code=409, detail="Дискуссия изменилась во время анализа. Запустите расчёт повторно.")

    stored = db.get(LlmAnalysis, discussion_id)
    if stored is None:
        stored = LlmAnalysis(discussion_id=discussion_id)
        db.add(stored)
    stored.model = analyzer.model
    stored.report = report.model_dump(mode="json")
    db.flush()
    result = get_results(discussion_id, db, "llm")
    db.commit()
    return result


@app.post("/api/discussions/{discussion_id}/analyze", dependencies=[Depends(require_user)])
def analyze_discussion(
    discussion_id: int, db: Session = Depends(get_db), method: AnalysisMethod = "heuristic",
):
    if method == "llm":
        return analyze_with_llm(db, discussion_id)

    lock_discussion(db, discussion_id)
    utterances = analysis_utterances(db, discussion_id)
    if not utterances:
        raise HTTPException(status_code=400, detail="Add utterances before analysis")

    raw = HeuristicParticipationAnalyzer().analyze(utterances)

    db.execute(delete(AnalysisResult).where(AnalysisResult.discussion_id == discussion_id))
    active_keys = set(db.scalars(select(Criterion.key).where(Criterion.active.is_(True))).all())
    for student_id, scores in raw.items():
        for key, value in scores.items():
            if key not in active_keys:
                continue
            db.add(
                AnalysisResult(
                    discussion_id=discussion_id,
                    student_id=student_id,
                    criterion_key=key,
                    score=value.score,
                    explanation=value.explanation,
                )
            )
    db.flush()
    result = get_results(discussion_id, db)
    db.commit()
    return result


@app.get("/api/discussions/{discussion_id}/results", dependencies=[Depends(require_user)])
def get_results(
    discussion_id: int, db: Session = Depends(get_db), method: AnalysisMethod = "heuristic",
):
    discussion = db.get(Discussion, discussion_id)
    if not discussion:
        raise HTTPException(status_code=404, detail="Discussion not found")

    criteria = db.scalars(select(Criterion).where(Criterion.active.is_(True)).order_by(Criterion.id)).all()
    criteria_by_key = {c.key: c for c in criteria}
    students = {m.student.id: m.student for m in discussion.group.memberships}

    model = None
    grouped: dict[int, dict[str, CriterionScore]] = defaultdict(dict)
    if method == "llm":
        stored = db.get(LlmAnalysis, discussion_id)
        if stored:
            model = stored.model
            report = LlmReport.model_validate(stored.report)
            for participant in report.participants:
                grouped[participant.student_id] = {
                    key: CriterionScore(value.score, value.explanation, tuple(value.evidence_utterance_ids))
                    for key, value in participant.scores
                }
    else:
        results = db.scalars(
            select(AnalysisResult).where(AnalysisResult.discussion_id == discussion_id)
        ).all()
        for item in results:
            grouped[item.student_id][item.criterion_key] = CriterionScore(item.score, item.explanation)

    response_students = []
    for student_id, student in students.items():
        items = grouped.get(student_id, {})
        weighted_sum = 0.0
        weight_sum = 0.0
        score_items = []
        for key, criterion in criteria_by_key.items():
            item = items.get(key)
            if item is None:
                continue
            weighted_sum += item.score * criterion.weight
            weight_sum += criterion.weight
            score_items.append(
                {
                    "key": criterion.key,
                    "name": criterion.name,
                    "score": item.score,
                    "weight": criterion.weight,
                    "explanation": item.explanation,
                    "evidence_utterance_ids": list(item.evidence_utterance_ids),
                }
            )
        overall = round(weighted_sum / weight_sum, 1) if weight_sum else None
        response_students.append(
            {
                "student_id": student_id,
                "student_name": student.full_name,
                "overall_score": overall,
                "scores": score_items,
            }
        )

    return {
        "discussion_id": discussion.id,
        "discussion_title": discussion.title,
        "method": method,
        "model": model,
        "students": response_students,
    }


@app.post("/api/demo/seed", dependencies=[Depends(require_user)])
def create_demo_data(db: Session = Depends(get_db)):
    existing = db.scalar(select(Group).where(Group.name == "М3О-101Б-25"))
    if existing:
        discussion = db.scalar(select(Discussion).where(Discussion.group_id == existing.id).order_by(Discussion.id.desc()))
        return {"group_id": existing.id, "discussion_id": discussion.id if discussion else None, "message": "Demo data already exists"}

    group = Group(name="М3О-101Б-25")
    db.add(group)
    db.flush()

    students = [
        Student(full_name="Анна Смирнова"),
        Student(full_name="Иван Петров"),
        Student(full_name="Мария Волкова"),
    ]
    db.add_all(students)
    db.flush()
    for student in students:
        db.add(GroupMember(group_id=group.id, student_id=student.id))

    discussion = Discussion(
        group_id=group.id,
        title="Выбор архитектуры учебного сервиса",
        topic="Монолитная или модульная архитектура для учебного проекта",
    )
    db.add(discussion)
    db.flush()

    demo_texts = [
        (students[0].id, "Предлагаю сначала сформулировать критерии. Во-первых, нам важна простота разработки, во-вторых, возможность расширения. Давайте сравним варианты по этим пунктам."),
        (students[1].id, "Я считаю, что для прототипа лучше монолит, потому что его быстрее собрать и проще тестировать. Например, нам не потребуется отдельная инфраструктура для сервисов."),
        (students[2].id, "Согласна, однако если модули будут логически разделены, позже их можно вынести отдельно. Поэтому я бы сохранила модульные границы внутри одного приложения."),
        (students[0].id, "Что думаете о хранении данных? Предлагаю использовать одну базу, а доступ разделить через слой репозиториев."),
        (students[1].id, "Это логично, поскольку для нашей нагрузки отдельные базы не дадут преимуществ. Следовательно, единая база уменьшит сложность прототипа."),
        (students[2].id, "Подведём итог: оставляем единое приложение и базу данных, но выделяем модули анализа, дискуссий и пользователей. Следующий шаг — определить API между ними."),
    ]
    for index, (student_id, text) in enumerate(demo_texts, start=1):
        db.add(Utterance(discussion_id=discussion.id, student_id=student_id, text=text, sequence_no=index))

    db.commit()
    return {"group_id": group.id, "discussion_id": discussion.id, "message": "Demo data created"}
