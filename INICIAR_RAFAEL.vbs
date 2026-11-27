' INICIAR RAFAEL (sem janela de terminal)
' De dois cliques aqui para ligar o assistente sem deixar o terminal preto na tela.
' - Primeira vez (ainda sem instalar): mostra a janela para voce acompanhar a instalacao.
' - Depois: o terminal fica escondido e o que ele escreveria vai para legacy\v164\memory\console.log.
' - Se o Rafael fechar em menos de 25 segundos, algo deu errado: avisa e aponta o log.
' Para ver o terminal de novo (diagnostico), use INICIAR_RAFAEL.bat.
Option Explicit
Dim sh, fso, root, app, started, mode, log, code, text
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
root = fso.GetParentFolderName(WScript.ScriptFullName)
app = root & "\legacy\v164"
If Not fso.FileExists(app & "\start_mark.bat") Then
    MsgBox "Nao achei legacy\v164\start_mark.bat nesta pasta:" & vbCrLf & root, 48, "Rafael"
    WScript.Quit 1
End If
sh.CurrentDirectory = app
log = app & "\memory\console.log"
If fso.FileExists(log) Then
    If fso.GetFile(log).Size > 2000000 Then fso.DeleteFile log, True
End If
sh.Environment("PROCESS")("RAFAEL_HIDDEN") = "1"
If fso.FileExists(app & "\.venv\.mark-installed") And fso.FileExists(app & "\config\api_keys.json") Then
    mode = 0
    text = "cmd /c start_mark.bat >> """ & log & """ 2>&1"
Else
    mode = 1
    text = "cmd /c start_mark.bat"
End If
started = Timer
code = sh.Run(text, mode, True)
If mode = 0 And (Timer - started) < 25 And (Timer - started) >= 0 Then
    MsgBox "O Rafael fechou logo depois de abrir." & vbCrLf & vbCrLf & "Veja o motivo no final deste arquivo:" & vbCrLf & log, 48, "Rafael"
End If
