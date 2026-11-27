import pytest
from pathlib import Path

from actions.nead_student_monitor import (
    _extract_activities,
    _extract_course_links,
    _extract_students,
    _risk_for_course,
    _student_users,
    _completion_metrics,
    nead_student_monitor,
)
from actions.skill_registry import list_skills


def test_nead_extractors():
    pytest.importorskip("bs4")  # extratores dependem do beautifulsoup4 (instalação completa)
    html = '''
    <a href="/course/view.php?id=12">Web Design</a>
    <a href="/course/view.php?id=12">Web Design</a>
    <a href="/user/view.php?id=77">ALUNO TESTE</a>
    <li class="activity"><a href="/mod/assign/view.php?id=44">Atividade 1</a></li>
    '''
    assert _extract_course_links(html)[0]["id"] == 12
    assert _extract_students(html)[0]["id"] == 77
    assert _extract_activities(html)[0]["id"] == 44


def test_nead_risk_is_bounded():
    result = _risk_for_course({"students": [{"id": i, "name": f"A{i}"} for i in range(10)],
                               "access": [], "activities": [], "progress_rows": []})
    assert result["level"] in {"NORMAL", "ATENÇÃO", "RISCO", "CRÍTICO"}
    assert result["students"] == 10


def test_nead_skill_is_installed():
    from actions.skill_registry import create_template

    create_template("nead_student_monitor", True)  # não depende de arquivo deixado por uso anterior (clone limpo)
    skills = list_skills()["skills"]
    assert any(item["name"] == "nead_student_monitor" for item in skills)


def test_nead_status_does_not_need_network():
    result = nead_student_monitor({"action": "status"})
    assert '"ok": true' in result.lower()


def test_nead_dual_role_filters_students_only():
    users = [
        {"id": 1, "fullname": "Mediador", "roles": [{"shortname": "mediador"}]},
        {"id": 2, "fullname": "Aluno A", "roles": [{"shortname": "student"}]},
        {"id": 3, "fullname": "Aluno B", "roles": [{"shortname": "aluno"}]},
    ]
    result = _student_users(users)
    assert [item["id"] for item in result] == [2, 3]


def test_nead_completion_metrics_counts_pending():
    course = {
        "completion": [{
            "user_id": 2,
            "name": "Aluno A",
            "ok": True,
            "statuses": [
                {"cmid": 10, "state": 1},
                {"cmid": 11, "state": 0},
                {"cmid": 12, "state": 2},
            ],
        }]
    }
    metrics = _completion_metrics(course)
    assert metrics[0]["pending_activities"] == 1
    assert metrics[0]["completed_activities"] == 2
    assert metrics[0]["completion_pct"] == 66.7


def test_nead_api_scan_scopes_dual_role_and_checks_each_student(monkeypatch):
    import actions.nead_student_monitor as mod

    calls = []

    def fake_api(function, **params):
        calls.append((function, params))
        if function == "core_webservice_get_site_info":
            return {"userid": 99, "fullname": "Mediador"}
        if function == "core_enrol_get_users_courses":
            return [
                {"id": 10, "fullname": "Turma do mediador", "roles": [{"shortname": "mediador"}]},
                {"id": 20, "fullname": "Curso como aluno", "roles": [{"shortname": "student"}]},
            ]
        if function == "core_enrol_get_enrolled_users":
            return [
                {"id": 1, "fullname": "Aluno A", "roles": [{"shortname": "student"}]},
                {"id": 2, "fullname": "Aluno B", "roles": [{"shortname": "student"}]},
                {"id": 99, "fullname": "Mediador", "roles": [{"shortname": "mediador"}]},
            ]
        if function == "core_course_get_contents":
            return [{"modules": [{"id": 55, "name": "Atividade", "modname": "assign", "completion": 1}]}]
        if function == "core_completion_get_activities_completion_status":
            return [{"cmid": 55, "state": 0}] if params["userid"] == 1 else [{"cmid": 55, "state": 1}]
        raise AssertionError(function)

    monkeypatch.setattr(mod, "_api_call", fake_api)
    monkeypatch.setattr(mod, "_load_config", lambda: {
        "role_context": "auto",
        "mediator_role_keywords": ["mediador"],
        "include_unknown_roles": False,
        "completion_enabled": True,
        "max_students_per_course": 120,
        "completion_workers": 2,
    })

    result = mod._api_scan()
    assert result["monitor_context"] == "mediator"
    assert [c["id"] for c in result["courses"]] == [10]
    course = result["courses"][0]
    assert [s["id"] for s in course["students"]] == [1, 2]
    assert {item["user_id"] for item in course["completion"]} == {1, 2}
    assert not any(
        fn == "core_completion_get_activities_completion_status" and params["userid"] == 99
        for fn, params in calls
    )
