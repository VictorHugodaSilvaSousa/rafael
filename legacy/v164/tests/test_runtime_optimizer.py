from core.runtime_optimizer import assess_resources, policy_intervals


def test_normal_resources_keep_visual_intervals_and_audio_policy():
    policy = assess_resources(35, 48)
    assert policy["level"] == "normal"
    assert policy["visual_factor"] == 1
    assert policy["audio_policy"] == "preservar pipeline PCM integralmente"
    assert policy["pause_hud"] is False
    scaled = policy_intervals(policy, animation_ms=240, metric_ms=20000, camera_s=0.16, face_s=2.0)
    assert scaled == {
        "animation_ms": 240,
        "metric_ms": 20000,
        "camera_s": 0.16,
        "face_s": 2.0,
        "level": "normal",
    }


def test_degraded_resources_scale_only_optional_visual_work():
    policy = assess_resources(86, 81)
    assert policy["level"] == "degraded"
    assert policy["visual_factor"] == 2
    assert policy["throttle_camera"] is True
    scaled = policy_intervals(policy, animation_ms=240, metric_ms=20000, camera_s=0.16, face_s=2.0)
    assert scaled["animation_ms"] == 480
    assert scaled["metric_ms"] == 40000
    assert scaled["camera_s"] == 0.32
    assert scaled["face_s"] == 4.0


def test_critical_resources_are_deferred_during_speech():
    policy = assess_resources(98, 93, speaking=True)
    assert policy["level"] == "critical"
    assert policy["visual_factor"] == 3
    assert policy["defer_until_speech_ends"] is True
    assert policy["pause_hud"] is True
    assert policy["audio_policy"] == "preservar pipeline PCM integralmente"
    scaled = policy_intervals(policy, animation_ms=240, metric_ms=20000, camera_s=0.16, face_s=2.0)
    assert scaled["animation_ms"] == 720
    assert scaled["metric_ms"] == 60000
    assert scaled["camera_s"] == 0.48
    assert scaled["face_s"] == 6.0


def test_invalid_values_are_bounded():
    policy = assess_resources("not-a-number", 150)
    assert policy["cpu_percent"] == 0.0
    assert policy["memory_percent"] == 100.0
    assert policy["level"] == "critical"
    scaled = policy_intervals(
        {"level": "unknown", "visual_factor": 99},
        animation_ms=240,
        metric_ms=20000,
        camera_s=0.16,
        face_s=2.0,
    )
    assert scaled["level"] == "normal"
    assert scaled["animation_ms"] == 240
