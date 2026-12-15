@echo off
rem Emergency restore: closes Cursor Teleport and brings the mouse cursor back.
if exist "%~dp0CursorTeleport.exe" (
    "%~dp0CursorTeleport.exe" --rescue
) else (
    "%~dp0..\.venv\Scripts\python.exe" -m cursor_teleport --rescue
)
