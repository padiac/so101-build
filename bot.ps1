# The arm's skills for a language model: .\bot.ps1 look | move red bowl | ...  (see tools/llm/tool.py)
& "$PSScriptRoot\.venv-win\Scripts\python.exe" "$PSScriptRoot\tools\llm\tool.py" @args
exit $LASTEXITCODE
