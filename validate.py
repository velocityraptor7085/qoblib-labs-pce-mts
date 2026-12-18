"""Validate an export with the two official tools. No automatic network or build steps."""
import argparse
import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def validate(export_root, checker, binary):
    if not checker.is_file() or not binary.is_file():
        raise FileNotFoundError('Both check_submission.py and the compiled check_labs are required')
    src = export_root / '02-labs' / 'submissions'
    if not src.is_dir():
        raise ValueError('Expected an export directory containing 02-labs/submissions')
    verified = 0
    with tempfile.TemporaryDirectory() as tmp:
        # Reproduce QOBLIB's checker discovery layout without modifying the export or upstream checkout.
        base = Path(tmp) / '02-labs'
        target = base / 'check/target/release/check_labs'
        target.parent.mkdir(parents=True)
        target.symlink_to(binary.resolve())
        shutil.copytree(src, base / 'submissions')
        subprocess.run([sys.executable, '-I', str(checker.resolve()), '--strict-problem-match',
                        '--all', str(base), '--quiet'], check=True)
        for summary in base.glob('submissions/*/labs*/*_summary.csv'):
            name = summary.parent.name
            with summary.open() as f:
                row, = csv.DictReader(f)
            traces = json.loads((summary.parent / f'{name}_objective_time_series.json').read_text())
            values = [t[-1]['Incumbent'] for t in traces]
            if (len(values)!=int(row['# Runs']) or len(values)<5 or min(values)!=int(row['Best Objective Value'])
                or int(row['# Successful Runs'])!=values.count(min(values))):
                raise ValueError(f'Inconsistent submission: {summary}')
            for i,value in enumerate(values):
                path = summary.parent / 'solutions' / f'{name}_solution_{i}.sol'
                result = subprocess.run([str(target), str(int(name[4:])), str(path), str(value)],
                                        capture_output=True, text=True)
                if result.returncode not in (0,20) or 'Energy cross-check OK' not in result.stdout:
                    raise ValueError(f'{path}: {result.stderr} {result.stdout}')
                verified += 1
    if not verified:
        raise ValueError('No solutions checked')
    print(f'Official Rust energy cross-checks: {verified} passed')


if __name__ == '__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('export',type=Path)
    cli.add_argument('checker',type=Path)
    cli.add_argument('binary',type=Path)
    args=cli.parse_args()
    validate(args.export, args.checker, args.binary)
