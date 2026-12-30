"""Canonical reproducible Windows standalone build for Doom Map Designer."""

from __future__ import annotations

import argparse
import configparser
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib


ROOT=Path(__file__).resolve().parents[1]
SOURCE_CONFIG=ROOT/"packaging"/"pysidedeploy.spec"
BUILD_ROOT=ROOT/"build"/"windows"
DIST_ROOT=ROOT/"dist"/"windows"
DEPLOY_WORK_ROOT=ROOT/"packaging"/"deployment"
NUITKA_VERSION="4.1.1"


def project_version():
    with (ROOT/"pyproject.toml").open("rb") as handle:return tomllib.load(handle)["project"]["version"]


def windows_version(value):
    parts=value.split(".")
    if not all(part.isdigit() for part in parts):raise ValueError(f"Windows build requires numeric project version: {value}")
    return ".".join([*parts,*(["0"]*(4-len(parts)))][:4])


def deployment_executable():
    candidate=ROOT/".venv"/"Scripts"/"pyside6-deploy.exe"
    if not candidate.exists():raise RuntimeError("pyside6-deploy is unavailable; install project dependencies first")
    return candidate


def safe_clean():
    for target in (BUILD_ROOT,DIST_ROOT,DEPLOY_WORK_ROOT):
        resolved=target.resolve()
        if ROOT.resolve() not in resolved.parents:raise RuntimeError(f"Refusing to clean outside repository: {resolved}")
        if target.exists():shutil.rmtree(target)


def configured_spec(mode):
    config=configparser.ConfigParser(interpolation=None);config.read(SOURCE_CONFIG,encoding="utf-8")
    name="DMD-dev" if mode=="diagnostic" else "DMD"
    console="force" if mode=="diagnostic" else "disable"
    version=project_version();extra=config["nuitka"]["extra_args"].replace("--windows-console-mode=disable",f"--windows-console-mode={console}")
    extra+=f" --product-name=\"Doom Map Designer\" --file-description=\"Doom Map Designer\" --product-version={windows_version(version)} --file-version={windows_version(version)}"
    config["app"]["title"]=name;config["app"]["exec_directory"]=str(DIST_ROOT).replace("\\","/");config["python"]["python_path"]=sys.executable.replace("\\","/");config["nuitka"]["extra_args"]=extra
    # The generated spec lives under build/windows, so relative template paths
    # must be resolved against the repository, not the generated spec directory.
    config["app"]["project_dir"]=ROOT.as_posix()
    config["app"]["input_file"]=(ROOT/"packaging"/"windows_entry.py").as_posix()
    BUILD_ROOT.mkdir(parents=True,exist_ok=True);path=BUILD_ROOT/f"pysidedeploy-{mode}.spec"
    with path.open("w",encoding="utf-8") as handle:config.write(handle)
    return path,name


def normalize_executable_name(name):
    bundle=DIST_ROOT/f"{name}.dist"
    expected=bundle/f"{name}.exe"
    generated=bundle/"windows_entry.exe"
    if generated.exists():
        # pyside6-deploy names the entry module, while DMD exposes a stable
        # product executable.  Always replace a stale product binary so an
        # incremental package and its smoke test cannot target an old build.
        generated.replace(expected)
    return expected


def find_executable(name):
    normalize_executable_name(name)
    matches=sorted(DIST_ROOT.rglob(f"{name}.exe"),key=lambda path:(len(path.parts),str(path)))
    if not matches:raise RuntimeError(f"Expected {name}.exe was not generated below {DIST_ROOT}")
    return matches[0]


def stage_distribution_documents(executable):
    bundle=executable.parent
    for source in (ROOT/"README.md",ROOT/"THIRD_PARTY_NOTICES.md"):
        if not source.exists():raise RuntimeError(f"Required distribution document is missing: {source.name}")
        shutil.copy2(source,bundle/source.name)
    license_path=ROOT/"LICENSE"
    if license_path.exists():shutil.copy2(license_path,bundle/license_path.name)


def build(mode="gui",clean=False,dry_run=False):
    if clean:safe_clean()
    spec,name=configured_spec(mode);command=[str(deployment_executable()),"-c",str(spec),"-f","--name",name,"--nuitka-version",NUITKA_VERSION]
    environment=os.environ.copy();environment["PYTHONPATH"]=str(ROOT/"src")
    if dry_run:command.append("--dry-run")
    result=subprocess.run(command,cwd=ROOT,env=environment,check=False)
    if result.returncode:return result.returncode,None
    if dry_run:return 0,None
    executable=find_executable(name);stage_distribution_documents(executable);return 0,executable


def smoke(executable):
    with tempfile.TemporaryDirectory(prefix="DMD Packaging Test ") as directory:
        root=Path(directory);project=root/"Projects"/"Unicode Ω Reference.dmd";project.parent.mkdir();shutil.copyfile(ROOT/"tests"/"fixtures"/"legacy"/"projects"/"dmd_m12_reference.dmd",project);saved=root/"Projects"/"Executable Save Test.dmd";report=root/"packaged-smoke.json"
        command=[str(executable),"--smoke-test",str(project),"--save-as",str(saved),"--smoke-output",str(report)]
        # A configured Doom 3 installation can require a cold PK4/VFS index on
        # first packaged startup.  Keep the smoke bounded, but do not confuse
        # that legitimate initialization with an application hang.
        result=subprocess.run(command,cwd=root,capture_output=True,text=True,timeout=180)
        if result.returncode:raise RuntimeError(f"Packaged smoke test failed ({result.returncode}): {result.stdout}\n{result.stderr}")
        payload=json.loads(report.read_text(encoding="utf-8"))
        if payload.get("status")!="PASS" or not payload.get("frozen"):raise RuntimeError(f"Invalid smoke report: {payload}")
        # Development loader verifies EXE -> DEV interoperability.
        sys.path.insert(0,str(ROOT/"src"));from dmd.persistence import DmdProjectStore
        loaded=DmdProjectStore().open(saved)
        if loaded.identity.id!=payload["project_id"]:raise RuntimeError("EXE -> DEV project identity mismatch")
        return payload


def main(argv=None):
    parser=argparse.ArgumentParser();parser.add_argument("--mode",choices=("gui","diagnostic"),default="gui");parser.add_argument("--clean",action="store_true");parser.add_argument("--dry-run",action="store_true");parser.add_argument("--skip-smoke",action="store_true");args=parser.parse_args(argv)
    code,executable=build(args.mode,args.clean,args.dry_run)
    if code:return code
    if executable:print(executable.relative_to(ROOT))
    if executable and not args.skip_smoke:
        payload=smoke(executable);print(f"packaged_smoke={payload['status']}")
    return 0


if __name__=="__main__":raise SystemExit(main())
