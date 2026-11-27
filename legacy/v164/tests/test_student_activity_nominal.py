import csv
from actions.student_activity_audit import audit_students, build_report

def write_csv(path, headers, rows):
    with path.open('w', newline='', encoding='utf-8') as f:
        w=csv.writer(f); w.writerow(headers); w.writerows(rows)

def test_nominal_names_are_exposed_and_non_active_access_rows_do_not_inflate(tmp_path):
    base=tmp_path/'materias'/'modulo 1'/'web'; base.mkdir(parents=True)
    write_csv(base/'número-de-estudantes-ativos.csv',['Nome do aluno','Hits no curso','Dias com acesso'],[['Ana',0,0],['Bruno',4,3]])
    write_csv(base/'-distribuição-do-acesso-aos-conteúdos-(recursos,-urls-e-páginas).csv',['Nome do aluno','Visualizações','Dias com acesso'],[['Ana',0,0],['Bruno',4,3],['Historico',0,0]])
    write_csv(base/'número-de-atividades-do-estudante.csv',['Nome do aluno','Atividades'],[['Ana',2],['Bruno',2]])
    write_csv(base/'tarefas-enviadas.csv',['Nome do aluno','Tarefas enviadas'],[['Bruno',2]])
    result=audit_students(str(tmp_path/'materias'))
    assert result['students']==2
    assert result['nomes_sem_acesso']==['Ana']
    assert 'Historico' not in result['nomes_sem_acesso']
    report=build_report(result)
    assert 'SEM ACESSO (NOMES)' in report
    assert '- Ana — modulo 1 / web' in report
