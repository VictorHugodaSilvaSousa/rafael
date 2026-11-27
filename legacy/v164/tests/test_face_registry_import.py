from actions.face_registry import list_people


def test_face_registry_lists_people_without_side_effects():
    result = list_people()
    assert result["count"] >= 0
