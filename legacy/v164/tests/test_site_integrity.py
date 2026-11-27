from actions import site_change_monitor as s

def test_security_alert_on_script_change():
    old={'scripts':[{'src':'https://cdn.example.com/a.js','sha256':'old'}]}
    html='<script src="https://cdn.example.com/a.js"></script>'
    new=s._script_integrity(html)
    # Hash is of src URL in lightweight mode; use synthetic previous for deterministic change.
    new['scripts'][0]['sha256']='new'
    alert=s._security_alert(new, old)
    assert alert['high_priority'] is True
    assert alert['changed_scripts']
