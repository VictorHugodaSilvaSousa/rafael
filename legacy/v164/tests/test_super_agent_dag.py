from actions.super_agent import Step, _dag_levels

def test_dag_levels_parallelize_independent_nodes():
    steps=[
        Step('a','reason','a',[]),
        Step('b','research','b',['a']),
        Step('c','files','c',['a']),
        Step('d','artifact','d',['b','c']),
    ]
    assert _dag_levels(steps)==[['a'],['b','c'],['d']]

def test_dag_cycle_is_rejected():
    steps=[Step('a','reason','a',['b']),Step('b','reason','b',['a'])]
    try:_dag_levels(steps)
    except ValueError as exc: assert 'ciclo' in str(exc)
    else: raise AssertionError('cycle not rejected')
