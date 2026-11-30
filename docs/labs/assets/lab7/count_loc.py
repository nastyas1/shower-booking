from collections import defaultdict
from pathlib import Path
import subprocess


paths = subprocess.check_output(
    ['git', 'ls-files', '-co', '--exclude-standard', '-z'],
).decode().split('\0')
counts = defaultdict(lambda: {'files': 0, 'physical': 0, 'code': 0})

for name in filter(None, paths):
    path = Path(name)
    if path.suffix not in {'.py', '.dart'}:
        continue
    if not name.startswith(('backend/', 'mobile/')):
        continue
    if any(part in {'.venv', 'build', '.dart_tool', '__pycache__'} for part in path.parts):
        continue

    if 'test' in path.parts or path.name.startswith('test'):
        category = 'tests'
    elif 'migrations' in path.parts:
        category = 'migrations'
    elif 'config' in path.parts:
        category = 'config'
    else:
        category = 'production'

    lines = path.read_text(encoding='utf-8').splitlines()
    if path.suffix == '.py':
        is_comment = lambda line: line.lstrip().startswith('#')
    else:
        is_comment = lambda line: line.lstrip().startswith(('//', '/*', '*'))
    code_lines = sum(bool(line.strip()) and not is_comment(line) for line in lines)

    item = counts[(path.parts[0], category)]
    item['files'] += 1
    item['physical'] += len(lines)
    item['code'] += code_lines

for (component, category), item in sorted(counts.items()):
    print(
        f"{component:8} {category:12} files={item['files']:2} "
        f"physical={item['physical']:4} code={item['code']:4}"
    )
