"""Select published release bytes per component, never build during deployment."""
import functools
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def module(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


planner = module(ROOT / 'scripts/plan-release-deploy.py')
ssm = module(HERE / 'ssm-deploy.py')
components = ('backend', 'frontend')


def accepted_run(protocol):
    decisions = re.findall(r'^Entscheid: (.*)$', protocol, re.M)
    runs = re.findall(r'^Staging-Run: (.*)$', protocol, re.M)
    if decisions != ['freigegeben'] or len(runs) != 1 or not re.fullmatch('[1-9][0-9]*', runs[0]):
        raise ValueError('Missing or rejected acceptance protocol')
    return runs[0]


def selection(running, desired):
    for versions in (running, desired):
        if set(versions) != set(components):
            raise ValueError('Incomplete version pair')
        for value in versions.values():
            planner.parse_version('v' + value)
    changed = [c for c in components if running[c] != desired[c]]
    return 'both' if len(changed) == 2 else next(iter(changed), 'none')


def check_report(report, tag, run, assets):
    required = dict(environment='staging', tag=tag, status='passed', run=run, assets=assets)
    if any(report.get(k) != v for k, v in required.items()):
        raise ValueError('Staging evidence or release hashes do not match')

git = planner.GitRead(ROOT)
api = planner.GitHubRead()


def check_hotfix(base, tag, paths):
    major, minor, patch = planner.parse_version(base)
    allowed = ('src/main/', 'src/test/', 'src/e2eTest/', 'frontend/', 'scripts/tests/')
    if (planner.parse_version(tag) != (major, minor, patch + 1)
            or not any(p.startswith(('src/test/', 'src/e2eTest/', 'scripts/tests/')) for p in paths)
            or not any(p.startswith(('src/main/', 'frontend/')) for p in paths)
            or any(p not in ('build.gradle', 'CHANGELOG.md') and not p.startswith(allowed) for p in paths)):
        raise ValueError('Expected a patch with application and regression test only')


def hotfix_base(tag, commit):
    if git.run('merge-base', '--is-ancestor', commit, 'origin/main', allow_failure=True).returncode == 0:
        return None
    major, minor, patch = planner.parse_version(tag)
    if patch == 0:
        raise ValueError('Only patch versions outside main')
    base = f'v{major}.{minor}.{patch-1}'
    before = git.resolve(f'refs/tags/{base}^{{commit}}')
    git.ensure_ancestor(before, 'origin/main')
    git.ensure_ancestor(before, commit)
    if (git.resolve('refs/remotes/origin/hotfix/' + tag[1:]) != commit
            or git.run('rev-list', '--merges', before + '..' + commit).stdout
            or git.run('merge-base', 'origin/main', commit).stdout.decode().strip() != before):
        raise ValueError('Unexpected branch, merge or base for hotfix')
    paths = git.run('diff', '--name-only', '--no-renames', before, commit).stdout.decode().splitlines()
    check_hotfix(base, tag, paths)
    from release_changes import version_only_change
    if not version_only_change(git.blob(before, 'build.gradle'), git.blob(commit, 'build.gradle'), base[1:], tag[1:]):
        raise ValueError('Hotfix may only change the version in build.gradle')
    return base


def get(path):
    return api('repos/' + os.environ['GITHUB_REPOSITORY'] + '/' + path)


@functools.lru_cache(None)
def release(tag):
    planner.parse_version(tag)
    commit = git.resolve(f'refs/tags/{tag}^{{commit}}')
    data = get('releases/tags/' + tag)
    if (data['tag_name'] != tag or data['prerelease'] or data['draft']
            or planner.remote_commit(api, os.environ['GITHUB_REPOSITORY'], tag) != commit
            or '**Commit:** ' + commit not in data['body'].splitlines()):
        raise ValueError('Not a published release at the expected commit: ' + tag)
    return commit, data, hotfix_base(tag, commit)


def fingerprints(versions):
    assets, commits = {}, {}
    for component in components:
        version = versions[component]
        commit, data, _ = release('v' + version)
        commits[component] = commit
        names = ([f'tictactest-{version}.jar', f'tictactest-runtime-{version}.zip']
                 if component == 'backend' else [f'tictactest-frontend-{version}.zip'])
        for name in names:
            digest, = [a['digest'] for a in data['assets'] if a['name'] == name]
            if not re.fullmatch('sha256:[0-9a-f]{64}', digest or ''):
                raise ValueError('Missing GitHub digest for ' + name)
            assets[name] = digest[7:]
    return assets, commits


def approval(tag):
    protocol = ROOT / 'docs/abnahme' / (tag + '.md')
    run = accepted_run(protocol.read_text(encoding='utf-8'))
    detail = get('actions/runs/' + run)
    if (detail['path'] != '.github/workflows/deploy.yml' or detail['head_branch'] != 'main'
            or detail['event'] not in ('workflow_run', 'workflow_dispatch') or detail['conclusion'] != 'success'
            or detail['head_repository']['full_name'] != os.environ['GITHUB_REPOSITORY']):
        raise ValueError('No green staging run on main')
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(['gh', 'run', 'download', run, '-n', 'environment-staging', '-D', folder], check=True)
        report = json.loads((Path(folder) / 'report.json').read_text())
    versions = report['versions']
    selection(versions, versions)
    assets, commits = fingerprints(versions)
    check_report(report, tag, run, assets)
    if report['commits'] != commits or report['commit'] != release(tag)[0]:
        raise ValueError('Tag moved since acceptance')
    return run, versions


def staging_versions(tag, running):
    commit, _, base = release(tag)
    # Never mix a hotfix with the newer candidate currently on staging.
    if base:
        running = dict.fromkeys(components, base[1:])
    result = dict(running)
    for component in components:
        old = 'v' + running[component]
        before = release(old)[0]
        if old != tag and planner.classify_between(git, before, commit, old, tag)[component]:
            result[component] = tag[1:]
    return result


def verify_unchanged(target, assets):
    # Even a no-op must prove which archives are installed, not just the HTTP labels.
    command = ssm.send(target, ['set -eu', 'cd /opt/tictactest',
                                'cat current/.receipt.json frontend-current/.receipt.json'])
    result = ssm.wait(target, command)
    if result['Status'] != 'Success':
        raise ValueError('Cannot read active receipts')
    rows = result['StandardOutputContent'].splitlines()
    actual = {k: v for line in rows for k, v in json.loads(line)['artifacts'].items()}
    if len(rows) != 2 or actual != assets:
        raise ValueError('Installed digests differ from release')


def main(mode):
    tag, env = os.environ['TAG'], os.environ['TARGET']
    if env not in ('staging', 'prod'):
        raise ValueError('Unknown environment')
    if os.environ['GITHUB_REF'] != 'refs/heads/main':
        raise ValueError('Deploy only runs from main')
    commit, _, base = release(tag)
    if os.getenv('EXPECTED_SHA') and commit != os.environ['EXPECTED_SHA']:
        raise ValueError('Tag does not match workflow SHA')
    desired = None
    if env == 'prod':
        run, desired = approval(tag)
        if mode == 'gate':
            with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
                print('accepted=' + run, file=out)
            with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as out:
                url = 'https://github.com/' + os.environ['GITHUB_REPOSITORY']
                print(f'[{tag}: Abnahme]({url}/blob/{git.resolve("HEAD")}/docs/abnahme/{tag}.md) · [Staging-Report]({url}/actions/runs/{run})', file=out)
        elif os.environ['ACCEPTED'] != run:
            raise ValueError('Acceptance changed during review')
    if mode == 'gate':
        return
    target = ssm.load_target()
    if target['environment'] != env or env != os.environ['TICTACTEST_CONFIGURED_ENVIRONMENT']:
        raise ValueError('Environment binding mismatch')
    ssm.preflight(target)
    running = ssm.public_versions(target['frontend'])
    if not desired:
        desired = staging_versions(tag, running)
    if base and env == 'prod' and any(running[c] not in (base[1:], desired[c]) for c in components):
        raise ValueError('Hotfix must start at the production baseline')
    for version in set(desired.values()):
        protocol = ROOT / 'docs/abnahme' / ('v' + version + '.md')
        if env == 'prod' and protocol.exists() and 'Entscheid: abgelehnt' in protocol.read_text():
            raise ValueError('Component belongs to a rejected release')
    changes = selection(running, desired)
    assets, commits = fingerprints(desired)
    report = dict(tag=tag, commit=commit, environment=env, run=os.environ['GITHUB_RUN_ID'],
                  before=running, versions=desired, components=changes, assets=assets,
                  commits=commits, status='failed')
    Path('report.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2), flush=True)
    ssm.configure_proxy(target)
    if changes != 'none':
        manifest = {k: report[k] for k in ('before', 'versions', 'assets')}
        ssm.deploy(tag[1:], changes, git.resolve('HEAD'), manifest)
    else:
        verify_unchanged(target, assets)
        ssm.verify_public(target['frontend'], desired)


if __name__ == '__main__':
    if sys.argv[1] == 'release':
        print(hotfix_base(os.environ['GITHUB_REF_NAME'], os.environ['GITHUB_SHA']) or '')
    else:
        main(sys.argv[1])
