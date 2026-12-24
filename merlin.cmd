@echo off
rem merlin: rounds, the background and the graphics card. See: merlin --help
set PYTHONPATH=%~dp0
python -m router.cli %*
