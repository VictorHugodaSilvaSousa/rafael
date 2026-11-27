from pathlib import Path
import sys
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle
from reportlab.lib import colors

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from actions.student_activity_audit import audit_students


def make_access_pdf(path: Path):
    c = canvas.Canvas(str(path), pagesize=A4)
    t = c.beginText(36, 800)
    content = '''Visualizacoes
Curso: [TDS_M1] Comunicação e Expressão 2026/2
Estudantes Hits no curso Dias com acesso
AFONSO HENRIQUE CRUZ SOUZA
Nenhum módulo foi acessado na última semana
44 10
Amanda Salazar Brandão
45 5
Sem acesso
ANA LUIZA PRATES
Francysberto Conceição dos Santos
'''
    for line in content.splitlines():
        t.textLine(line)
    c.drawText(t); c.showPage(); c.save()


def make_activity_pdf(path: Path):
    doc = SimpleDocTemplate(str(path), pagesize=A4)
    table = Table([
        ['Nome do aluno', 'Atividades', 'Tarefas enviadas', 'Status'],
        ['Ana Luiza Prates', '5', '0', 'Pendente'],
        ['Bruno Silva', '5', '3', 'Parcial'],
        ['Carlos Souza', '5', '5', 'Concluído'],
    ])
    table.setStyle(TableStyle([('GRID', (0,0), (-1,-1), 0.5, colors.grey)]))
    doc.build([table])


def test_pdf_visualization_and_activity_audit(tmp_path):
    access = tmp_path / 'visualizacoes.pdf'
    activities = tmp_path / 'atividades.pdf'
    make_access_pdf(access)
    make_activity_pdf(activities)
    result = audit_students(str(tmp_path))
    names = {x['name'] for x in result['details']}
    assert result['ok']
    assert {'AFONSO HENRIQUE CRUZ SOUZA', 'Amanda Salazar Brandão', 'ANA LUIZA PRATES', 'Francysberto Conceição dos Santos'}.issubset(names)
    ana = next(x for x in result['details'] if x['name'] == 'ANA LUIZA PRATES')
    assert ana['access_status'] == 'NÃO ACESSOU'
    assert ana['activity_status'] == 'NÃO RESPONDEU'
    amanda = next(x for x in result['details'] if x['name'] == 'Amanda Salazar Brandão')
    assert amanda['hits'] == 45 and amanda['days'] == 5
