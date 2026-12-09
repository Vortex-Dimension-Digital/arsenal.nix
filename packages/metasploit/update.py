#!/usr/bin/env python3
"""Update metasploit.

nix-update cannot regenerate the Ruby gemset, so this updater:
  1. finds the latest upstream tag and stops if it is already packaged,
  2. points the Gemfile at it,
  3. relocks with bundler and regenerates gemset.nix with bundix,
  4. hands the version to nix-update, which rewrites the source hash.

bundler/bundix and the native libraries they need are not on the update app's
PATH, so when they are missing the script re-execs itself inside `nix shell`.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

# Toolchain used to relock and regenerate the gemset, mirrored from the upstream
# nixpkgs updater.
NIX_SHELL_TOOLS = [
    "bundix",
    "git",
    "libiconv",
    "libpcap",
    "libxml2",
    "libxslt",
    "pkg-config",
    "postgresql",
    "ruby.devEnv",
    "sqlite",
]

BOOTSTRAP_MARKER = "METASPLOIT_UPDATE_BOOTSTRAPPED"


def reexec_in_nix_shell() -> None:
    tools = NIX_SHELL_TOOLS
    # `nix shell` puts its tools ahead of the current PATH, so only add
    # nix-update when it is missing. The update app and development shell
    # provide the flake-pinned nix-update, which the registry's must not shadow.
    if shutil.which("nix-update") is None:
        tools = [*tools, "nix-update"]
    installables = [f"nixpkgs#{tool}" for tool in tools]
    env = {**os.environ, BOOTSTRAP_MARKER: "1"}
    os.execvpe(
        "nix",
        ["nix", "shell", *installables, "--command", sys.executable, str(HERE / "update.py")],
        env,
    )


def latest_tag() -> str:
    feed = "https://github.com/rapid7/metasploit-framework/tags.atom"
    with urllib.request.urlopen(feed) as response:
        titles = re.findall(r"<title>([^<]+)</title>", response.read().decode())
    # The first <title> names the feed; tag entries follow, newest first.
    versions = [title for title in titles if re.fullmatch(r"\d+(?:\.\d+)+", title)]
    if not versions:
        raise SystemExit("could not find a metasploit tag in the atom feed")
    return versions[0]


def current_version() -> str:
    match = re.search(r'^\s*version = "([^"]+)";', (HERE / "package.nix").read_text(), re.M)
    if not match:
        raise SystemExit("could not find the metasploit version in package.nix")
    return match.group(1)


def regenerate_gemset(version: str) -> None:
    gemfile = HERE / "Gemfile"
    gemfile.write_text(
        re.sub(r"refs/tags/[^\"]+", f"refs/tags/{version}", gemfile.read_text())
    )

    lock_env = {**os.environ, "BUNDLE_FORCE_RUBY_PLATFORM": "true"}
    subprocess.run(["bundle", "lock", "--update"], cwd=HERE, env=lock_env, check=True)
    subprocess.run(["bundix"], cwd=HERE, check=True)

    # bundix emits a `dependencies = [...]` line per gem; the bundlerEnv build
    # only needs nokogiri's, which bundix misses. Drop them all, add nokogiri's
    # back (mirrors the upstream nixpkgs updater).
    gemset = HERE / "gemset.nix"
    kept = [
        line
        for line in gemset.read_text().splitlines(keepends=True)
        if not re.match(r"\s*dependencies =", line)
    ]
    gemset.write_text(
        "".join(kept).replace(
            "nokogiri = {",
            'nokogiri = {\n    dependencies = ["mini_portile2" "racc"];',
        )
    )


def main() -> None:
    version = latest_tag()
    # Relocking without a new tag only churns transitive gem versions, which
    # costs a pull request and a full rebuild for no metasploit change.
    if version == current_version():
        print(f"metasploit is already at {version}")
        return

    if BOOTSTRAP_MARKER not in os.environ and shutil.which("bundix") is None:
        reexec_in_nix_shell()

    regenerate_gemset(version)
    subprocess.run(
        ["nix-update", "--flake", "metasploit", "--version", version],
        cwd=ROOT,
        check=True,
    )
    # bundix emits gemset.nix in its own style; format it so CI's fmt check passes.
    subprocess.run(["nix", "fmt", "--", str(HERE)], cwd=ROOT, check=True)


main()
