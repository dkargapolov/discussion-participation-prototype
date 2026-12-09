from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class UtteranceData:
    student_id: int
    text: str
    utterance_id: int | None = None


@dataclass(frozen=True)
class CriterionScore:
    score: float
    explanation: str
    evidence_utterance_ids: tuple[int, ...] = ()


class HeuristicParticipationAnalyzer:
    """Прозрачный заменяемый прототип будущего ИИ-анализатора.

    Он не пытается достоверно оценить педагогические качества человека. Его цель —
    обеспечить воспроизводимый сквозной сценарий прототипа: текст реплик -> признаки
    -> баллы по нескольким шкалам -> агрегированный результат.
    """

    initiative_markers = (
        "предлагаю", "давайте", "начнем", "начнём", "можем сделать", "нужно сделать",
        "я считаю", "мой вариант", "предлагаю рассмотреть",
    )
    coordination_markers = (
        "подведем итог", "подведём итог", "итого", "разделим", "распределим",
        "следующий шаг", "вернемся к", "вернёмся к", "давайте решим",
    )
    argument_markers = (
        "потому что", "поскольку", "так как", "поэтому", "следовательно",
        "например", "это подтверждает", "данные показывают", "согласно", "факт",
    )
    logic_markers = (
        "во-первых", "во-вторых", "в-третьих", "с одной стороны", "с другой стороны",
        "таким образом", "следовательно", "если", "то", "однако", "значит",
    )
    interaction_markers = (
        "согласен", "согласна", "не согласен", "не согласна", "продолжая мысль",
        "отвечая на", "что думаете", "как вы считаете", "уточню", "вопрос",
    )

    criterion_keys = ("leadership", "argumentation", "logic", "engagement", "interaction")

    @staticmethod
    def _clip(value: float) -> float:
        return round(max(0.0, min(100.0, value)), 1)

    @staticmethod
    def _count_markers(text: str, markers: tuple[str, ...]) -> int:
        low = text.lower()
        return sum(low.count(marker) for marker in markers)

    @staticmethod
    def _word_count(text: str) -> int:
        return len(re.findall(r"[A-Za-zА-Яа-яЁё0-9-]+", text))

    @staticmethod
    def _saturating(value: float, target: float) -> float:
        if value <= 0:
            return 0.0
        return 1.0 - math.exp(-value / target)

    def analyze(self, utterances: list[UtteranceData]) -> dict[int, dict[str, CriterionScore]]:
        if not utterances:
            return {}

        by_student: dict[int, list[str]] = defaultdict(list)
        for utterance in utterances:
            by_student[utterance.student_id].append(utterance.text)

        total_turns = len(utterances)
        total_words = max(1, sum(self._word_count(u.text) for u in utterances))
        results: dict[int, dict[str, CriterionScore]] = {}

        for student_id, texts in by_student.items():
            joined = " ".join(texts)
            turns = len(texts)
            words = self._word_count(joined)
            turn_share = turns / total_turns
            word_share = words / total_words
            questions = joined.count("?")

            initiative = self._count_markers(joined, self.initiative_markers)
            coordination = self._count_markers(joined, self.coordination_markers)
            arguments = self._count_markers(joined, self.argument_markers)
            logic = self._count_markers(joined, self.logic_markers)
            interaction = self._count_markers(joined, self.interaction_markers)
            number_refs = len(re.findall(r"\b\d+(?:[.,]\d+)?\b", joined))

            leadership = self._clip(
                10
                + 28 * self._saturating(turn_share, 0.25)
                + 22 * self._saturating(initiative, 2)
                + 18 * self._saturating(coordination, 1.5)
                + 12 * self._saturating(questions, 2)
            )

            argumentation = self._clip(
                12
                + 48 * self._saturating(arguments, 3)
                + 15 * self._saturating(number_refs, 2)
                + 25 * self._saturating(words / max(turns, 1), 35)
            )

            logicality = self._clip(
                15
                + 55 * self._saturating(logic, 4)
                + 20 * self._saturating(arguments, 3)
                + 10 * self._saturating(words / max(turns, 1), 45)
            )

            engagement = self._clip(
                15
                + 35 * self._saturating(turn_share, 0.30)
                + 35 * self._saturating(word_share, 0.30)
                + 15 * self._saturating(turns, 4)
            )

            interaction_score = self._clip(
                10
                + 45 * self._saturating(interaction, 3)
                + 25 * self._saturating(questions, 2)
                + 20 * self._saturating(turn_share, 0.30)
            )

            results[student_id] = {
                "leadership": CriterionScore(
                    leadership,
                    f"Реплик: {turns}; доля реплик: {turn_share:.0%}; инициативные маркеры: {initiative}; организационные маркеры: {coordination}.",
                ),
                "argumentation": CriterionScore(
                    argumentation,
                    f"Маркеры аргументации: {arguments}; числовые/фактические ссылки: {number_refs}; слов: {words}.",
                ),
                "logic": CriterionScore(
                    logicality,
                    f"Структурные/логические маркеры: {logic}; причинно-следственные маркеры: {arguments}.",
                ),
                "engagement": CriterionScore(
                    engagement,
                    f"Реплик: {turns} из {total_turns}; слов: {words} из {total_words}.",
                ),
                "interaction": CriterionScore(
                    interaction_score,
                    f"Маркеры взаимодействия: {interaction}; вопросов: {questions}; доля реплик: {turn_share:.0%}.",
                ),
            }

        return results
