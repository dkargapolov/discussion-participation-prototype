from app.analyzer import HeuristicParticipationAnalyzer, UtteranceData


def test_analyzer_returns_all_criteria_and_scores_in_range():
    analyzer = HeuristicParticipationAnalyzer()
    result = analyzer.analyze(
        [
            UtteranceData(1, "Предлагаю начать с критериев. Во-первых, это упростит сравнение."),
            UtteranceData(2, "Согласен, потому что критерии дадут понятную основу."),
            UtteranceData(1, "Давайте подведём итог. Что думаете о втором варианте?"),
        ]
    )

    assert set(result) == {1, 2}
    assert set(result[1]) == {"leadership", "argumentation", "logic", "engagement", "interaction"}
    for student_scores in result.values():
        for criterion in student_scores.values():
            assert 0 <= criterion.score <= 100
            assert criterion.explanation


def test_more_initiative_increases_leadership_signal():
    analyzer = HeuristicParticipationAnalyzer()
    result = analyzer.analyze(
        [
            UtteranceData(1, "Предлагаю начать. Давайте распределим задачи. Подведём итог после обсуждения."),
            UtteranceData(2, "Хорошо."),
        ]
    )
    assert result[1]["leadership"].score > result[2]["leadership"].score
