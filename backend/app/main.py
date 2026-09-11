from __future__ import annotations

from collections import defaultdict

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .analyzer import HeuristicParticipationAnalyzer, UtteranceData
from .auth import authenticate, create_token, require_user
from .database import Base, SessionLocal, engine, get_db
from .models import AnalysisResult, Criterion, Discussion, Group, GroupMember, Student, Utterance
from .schemas import CriterionUpdate, DiscussionCreate, GroupCreate, LoginRequest, StudentCreate, TokenResponse, UtteranceCreate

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


@app.post("/api/discussions/{discussion_id}/utterances", dependencies=[Depends(require_user)])
def add_utterance(discussion_id: int, payload: UtteranceCreate, db: Session = Depends(get_db)):
    discussion = db.get(Discussion, discussion_id)
    if not discussion:
        raise HTTPException(status_code=404, detail="Discussion not found")
    valid_student = db.scalar(
        select(GroupMember).where(
            GroupMember.group_id == discussion.group_id,
            GroupMember.student_id == payload.student_id,
        )
    )
    if not valid_student:
        raise HTTPException(status_code=400, detail="Student is not a member of this group")
    max_sequence = db.scalar(
        select(func.max(Utterance.sequence_no)).where(Utterance.discussion_id == discussion_id)
    ) or 0
    utterance = Utterance(
        discussion_id=discussion_id,
        student_id=payload.student_id,
        text=payload.text,
        sequence_no=max_sequence + 1,
    )
    db.add(utterance)
    db.commit()
    db.refresh(utterance)
    return {"id": utterance.id, "student_id": utterance.student_id, "text": utterance.text, "sequence_no": utterance.sequence_no}


@app.post("/api/discussions/{discussion_id}/analyze", dependencies=[Depends(require_user)])
def analyze_discussion(discussion_id: int, db: Session = Depends(get_db)):
    discussion = db.get(Discussion, discussion_id)
    if not discussion:
        raise HTTPException(status_code=404, detail="Discussion not found")

    utterances = db.scalars(
        select(Utterance).where(Utterance.discussion_id == discussion_id).order_by(Utterance.sequence_no, Utterance.id)
    ).all()
    if not utterances:
        raise HTTPException(status_code=400, detail="Add utterances before analysis")

    analyzer = HeuristicParticipationAnalyzer()
    raw = analyzer.analyze([UtteranceData(student_id=u.student_id, text=u.text) for u in utterances])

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
    db.commit()
    return get_results(discussion_id, db)


@app.get("/api/discussions/{discussion_id}/results", dependencies=[Depends(require_user)])
def get_results(discussion_id: int, db: Session = Depends(get_db)):
    discussion = db.get(Discussion, discussion_id)
    if not discussion:
        raise HTTPException(status_code=404, detail="Discussion not found")

    criteria = db.scalars(select(Criterion).where(Criterion.active.is_(True)).order_by(Criterion.id)).all()
    criteria_by_key = {c.key: c for c in criteria}
    results = db.scalars(
        select(AnalysisResult).where(AnalysisResult.discussion_id == discussion_id)
    ).all()
    students = {m.student.id: m.student for m in discussion.group.memberships}

    grouped: dict[int, list[AnalysisResult]] = defaultdict(list)
    for item in results:
        grouped[item.student_id].append(item)

    response_students = []
    for student_id, student in students.items():
        items = grouped.get(student_id, [])
        weighted_sum = 0.0
        weight_sum = 0.0
        score_items = []
        for item in items:
            criterion = criteria_by_key.get(item.criterion_key)
            if not criterion:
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
