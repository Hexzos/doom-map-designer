"""List/export the proposed public working tree without modifying Git or originals."""
from pathlib import Path
import argparse
import json
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ROOT_FILES = {'README.md', 'CHANGELOG.md', 'THIRD_PARTY_NOTICES.md', 'agents.md',
              'AGENTS.md', 'pyproject.toml', 'main.py', '.gitignore', 'LICENSE'}
PUBLIC_ROOTS = {'src', 'tests', 'docs', 'scripts', 'packaging', 'profiles', 'templates', 'assets'}
EXCLUDED_DOCS = {
    'publication_cleanup_manifest.md', 'm15_public_repository_audit.md',
    'm15_final_review.md', 'm15_2b_final_acceptance_report.md',
    'm15_8_integrated_acceptance.md', 'm15_3b_authoring_ux_audit.md',
    'doom3_dimensional_study.md', 'doom3_dimensional_study_d4.md',
    'doom3_dimensional_study_d4_1.md', 'doom3_dimensional_study_d5.md',
    'doom3_dimensional_profile_d5_1.md',
}
CACHE_PARTS = {'__pycache__', '.pytest_cache', '.mypy_cache', '.ruff_cache', 'deployment'}


def selected(path):
    parts = Path(path).parts
    if len(parts) == 1:
        return path in ROOT_FILES
    if parts[0] not in PUBLIC_ROOTS or any(p in CACHE_PARTS for p in parts):
        return False
    if parts[0] == 'src' and parts[1] != 'dmd':
        return False
    if parts[0] == 'docs' and parts[-1] in EXCLUDED_DOCS:
        return False
    if Path(path).suffix.lower() in {'.pyc', '.pyo', '.log', '.tmp', '.exe', '.dll'}:
        return False
    return True


def git_files(*args):
    return set(subprocess.check_output(['git', 'ls-files', *args], cwd=ROOT,
                                      text=True).splitlines())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report-dir', type=Path)
    parser.add_argument('--export', type=Path, help='New, empty directory for validation only')
    args = parser.parse_args()
    tracked = git_files()
    untracked = git_files('--others', '--exclude-standard')
    # Working contents, not HEAD: include current untracked production code.
    candidates = tracked | untracked
    keep = sorted(p for p in candidates if selected(p) and (ROOT/p).is_file())
    reports = {'public-files': keep,
               'tracked-public': sorted(tracked & set(keep)),
               'tracked-exclude': sorted(p for p in tracked if not selected(p)),
               'untracked-public': sorted(untracked & set(keep)),
               'ignored-local': sorted(git_files('--others', '--ignored', '--exclude-standard'))}
    if args.report_dir:
        args.report_dir.mkdir(parents=True, exist_ok=True)
        for name, values in reports.items():
            (args.report_dir/(name+'.txt')).write_text('\n'.join(values)+'\n', encoding='utf-8')
    if args.export:
        target = args.export.resolve()
        if target == ROOT or ROOT in target.parents:
            raise SystemExit('Export must be outside the original repository.')
        if target.exists() and any(target.iterdir()):
            raise SystemExit('Export destination must be empty; nothing overwritten.')
        target.mkdir(parents=True, exist_ok=True)
        for name in keep:
            destination = target/name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT/name, destination)
    print(json.dumps({name:len(values) for name, values in reports.items()}, indent=2))
    print('LICENSE: '+('present; verify metadata consistency' if (ROOT/'LICENSE').exists() else 'MISSING / PUBLICATION_BLOCKED'))


if __name__ == '__main__':
    main()
