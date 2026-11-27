from pathlib import Path
import csv
import zipfile

from actions.student_activity_audit import audit_students


def write_csv(path, headers, rows):
    with path.open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f); w.writerow(headers); w.writerows(rows)


def test_audit_detects_inactive_and_unanswered_from_csvs(tmp_path):
    active = tmp_path / 'número-de-estudantes-ativos.csv'
    acts = tmp_path / 'número-de-atividades-do-estudante.csv'
    sent = tmp_path / 'tarefas-enviadas.csv'
    write_csv(active, ['Nome do aluno', 'Hits no curso', 'Dias com acesso'], [
        ['Ana', 0, 0], ['Bruno', 4, 2], ['Carlos', 2, 1]])
    write_csv(acts, ['Nome do aluno', 'Atividades'], [['Ana', 3], ['Bruno', 3], ['Carlos', 1]])
    write_csv(sent, ['Nome do aluno', 'Tarefas enviadas'], [['Bruno', 2]])
    # audit works on a directory only through individual source files; package them in ZIP
    z = tmp_path / 'dados.zip'
    with zipfile.ZipFile(z, 'w') as archive:
        for p in (active, acts, sent): archive.write(p, p.name)
    result = audit_students(str(z))
    assert result['ok'] is True
    assert result['sem_acesso'] == ['Ana']
    assert result['sem_atividade'] == ['Ana', 'Carlos']

def test_audit_uses_access_distribution_and_reports_module_subject(tmp_path):
    base = tmp_path / 'materias' / 'modulo 1' / 'web'
    base.mkdir(parents=True)
    write_csv(base / 'número-de-estudantes-ativos.csv', ['Nome do aluno'], [
        ['Ana'], ['Bruno'], ['Carla']])
    write_csv(base / '-distribuição-do-acesso-aos-conteúdos-(recursos,-urls-e-páginas).csv',
              ['Nome do aluno', 'Visualizações', 'Dias com acesso'], [
                  ['Ana', 0, 0], ['Bruno', 5, 3], ['Carla', 2, 1]])
    write_csv(base / 'número-de-atividades-do-estudante.csv', ['Nome do aluno', 'Atividades'], [
        ['Ana', 2], ['Bruno', 2], ['Carla', 2]])
    write_csv(base / 'tarefas-enviadas.csv', ['Nome do aluno', 'Tarefas enviadas'], [
        ['Bruno', 2], ['Carla', 1]])
    result = audit_students(str(tmp_path / 'materias'))
    assert result['ok'] is True
    assert result['sem_acesso'] == ['Ana']
    assert result['sem_atividade'] == ['Ana']
    assert result['courses'][0]['module'] == 'modulo 1'
    assert result['courses'][0]['subject'] == 'web'
    ana = result['details'][0]
    assert ana['module'] == 'modulo 1'
    assert ana['subject'] == 'web'
    assert ana['hits'] == 0
    assert ana['days'] == 0
