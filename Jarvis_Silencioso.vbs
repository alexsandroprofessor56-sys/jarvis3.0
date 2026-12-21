Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

' Pasta onde este arquivo .vbs esta localizado (portavel)
JarvisDir = fso.GetParentFolderName(WScript.ScriptFullName)

WshShell.CurrentDirectory = JarvisDir
WshShell.Run """" & JarvisDir & "\.venv\Scripts\pythonw.exe"" ""orquestrador.py""", 0, False
Set WshShell = Nothing
Set fso = Nothing