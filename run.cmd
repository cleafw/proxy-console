@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PYW=E:\Environment\Python310\pythonw.exe"
if not exist "%PYW%" set "PYW=pythonw"
start "" "%PYW%" "src\main.py"