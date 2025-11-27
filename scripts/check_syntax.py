import py_compile, sys
for p in (r'.\src\agents\poem_analysis_agent.py', r'.\src\agents\refinement_agent.py'):
    try:
        py_compile.compile(p, doraise=True)
        print('OK:', p)
    except Exception as e:
        print('ERR:', p, e); sys.exit(1)
