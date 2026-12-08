#!/usr/bin/env python3
"""Behavior-driven test suite for tools/.local/bin/clsp-start across diverse environments."""

import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CLSP_START = REPO_ROOT / "tools" / ".local" / "bin" / "clsp-start"


def write_executable(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def make_env(fake_bin: Path, *, include_system: bool = False, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    # Keep python3 reachable while controlling which build tools are visible.
    py_dir = str(Path(os.sys.executable).resolve().parent)
    parts = [str(fake_bin)]
    if include_system:
        parts.append(env.get("PATH", ""))
    else:
        parts.extend([py_dir, "/usr/bin", "/bin"])
    env["PATH"] = ":".join(p for p in parts if p)
    if extra:
        env.update(extra)
    return env


def run_cli(
    args: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [os.sys.executable, str(CLSP_START), *args],
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def install_fake_bazel(
    fake_bin: Path,
    *,
    name: str = "bazel",
    execroot: Path,
    output_base: Path,
    query_map: dict[str, str] | None = None,
    aquery_map: dict[str, tuple[int, dict]] | None = None,
    log_file: Path | None = None,
    omit_info_keys: bool = False,
) -> None:
    cfg = {
        "execroot": str(execroot),
        "output_base": str(output_base),
        "query_map": query_map or {},
        "aquery_map": {k: [rc, payload] for k, (rc, payload) in (aquery_map or {}).items()},
        "log_file": str(log_file) if log_file else "",
        "omit_info_keys": omit_info_keys,
    }
    cfg_path = fake_bin / f".{name}_cfg.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    script = f"""#!{os.sys.executable}
import json, sys
cfg = json.load(open({str(cfg_path)!r}))
argv = sys.argv[1:]
if cfg["log_file"]:
    with open(cfg["log_file"], "a", encoding="utf-8") as f:
        f.write(json.dumps(argv) + "\\n")
sub = argv[0] if argv else ""
if sub == "info":
    if not cfg["omit_info_keys"]:
        print(f"execution_root: {{cfg['execroot']}}")
        print(f"output_base: {{cfg['output_base']}}")
    sys.exit(0)
if sub == "query":
    expr = argv[-1]
    for needle, out in cfg["query_map"].items():
        if needle in expr:
            print(out)
            sys.exit(0)
    sys.exit(0)
if sub == "aquery":
    expr = next((a for a in argv[1:] if not a.startswith("-")), "")
    for needle, pair in cfg["aquery_map"].items():
        if needle in expr:
            rc, payload = pair
            print(json.dumps(payload))
            sys.exit(rc)
    print(json.dumps({{"actions": []}}))
    sys.exit(0)
sys.exit(2)
"""
    write_executable(fake_bin / name, script)


def install_fake_xcode(fake_bin: Path, sdk: str, dev: str) -> None:
    write_executable(fake_bin / "xcrun", f"#!/bin/sh\necho {sdk}\n")
    write_executable(fake_bin / "xcode-select", f"#!/bin/sh\necho {dev}\n")


class TestClspStartBazel(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.fake_bin = self.root / "bin"
        self.fake_bin.mkdir()
        self.ws = self.root / "ws"
        self.ws.mkdir()
        (self.ws / ".git").mkdir()
        (self.ws / "MODULE.bazel").write_text("", encoding="utf-8")
        self.execroot = self.root / "execroot"
        self.output_base = self.root / "output_base"
        self.execroot.mkdir()
        self.output_base.mkdir()
        self.log = self.root / "bazel.log"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def logged_calls(self) -> list[list[str]]:
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines() if line.strip()]

    def test_macos_rewrites_wrappers_xcode_sdk_external_virtual_includes_and_c_vs_cpp(self) -> None:
        (self.ws / "xla" / "pkg").mkdir(parents=True)
        (self.output_base / "external" / "abseil-cpp+").mkdir(parents=True)
        (self.output_base / "external" / "protobuf+" / "src").mkdir(parents=True)
        (self.output_base / "external" / "protobuf+" / "third_party" / "utf8_range").mkdir(parents=True)
        (self.output_base / "external" / "ext_repo").mkdir(parents=True)

        actions = [
            {
                "mnemonic": "CppCompile",
                "arguments": [
                    "bazel-out/darwin_arm64-opt/bin/external/apple_support+/crosstool/wrapped_clang_pp",
                    "-fdebug-prefix-map=__BAZEL_EXECUTION_ROOT__=.",
                    "-iquote",
                    ".",
                    "-iquote",
                    "external/abseil-cpp+",
                    "-isystem",
                    "bazel-out/darwin_arm64-opt/bin/external/protobuf+/src/google/protobuf/_virtual_includes/arena",
                    "-isystem",
                    "bazel-out/darwin_arm64-opt/bin/external/protobuf+/third_party/utf8_range/_virtual_includes/utf8",
                    "-isystem",
                    "bazel-out/darwin_arm64-opt/bin/xla/pkg/_virtual_includes/local_hdr",
                    "-Iexternal/abseil-cpp+",
                    "-isysroot",
                    "__BAZEL_XCODE_SDKROOT__",
                    "-F__BAZEL_XCODE_DEVELOPER_DIR__/Frameworks",
                    "-std=c++20",
                    "-c",
                    "xla/pkg/foo.cc",
                ],
            },
            {
                "mnemonic": "CppCompile",
                "arguments": [
                    "external/local_config_cc/cc_wrapper.sh",
                    "-c",
                    "xla/pkg/plain.c",
                ],
            },
            {
                "mnemonic": "CppCompile",
                "arguments": [
                    "/usr/bin/g++",
                    "-c",
                    "external/ext_repo/lib.cc",
                ],
            },
            {
                "mnemonic": "CppCompile",
                "arguments": [
                    "/usr/bin/g++",
                    "-c",
                    "bazel-out/darwin_arm64-opt/bin/xla/pkg/gen.pb.cc",
                ],
            },
            {"mnemonic": "CppLink", "arguments": ["clang++", "-o", "app"]},
        ]
        install_fake_bazel(
            self.fake_bin,
            execroot=self.execroot,
            output_base=self.output_base,
            aquery_map={"//xla/pkg:all": (0, {"actions": actions})},
            log_file=self.log,
        )
        install_fake_xcode(self.fake_bin, "/Fake/MacOSX.sdk", "/Fake/Dev")
        env = make_env(self.fake_bin)

        res = run_cli(["//xla/pkg:all"], cwd=self.ws, env=env)
        self.assertEqual(res.returncode, 0, res.stderr)

        cdb = json.loads((self.ws / "compile_commands.json").read_text(encoding="utf-8"))
        by_file = {e["file"]: e for e in cdb}
        self.assertEqual(len(by_file), 4)

        cpp_entry = by_file[str(self.ws / "xla/pkg/foo.cc")]
        cpp_args = cpp_entry["arguments"]
        self.assertEqual(cpp_entry["directory"], str(self.ws))
        self.assertEqual(cpp_args[0], "clang++")
        self.assertIn(f"-fdebug-prefix-map={self.execroot}=.", cpp_args)
        self.assertIn(str(self.ws), cpp_args)
        self.assertIn(str(self.output_base / "external/abseil-cpp+"), cpp_args)
        self.assertIn(f"-I{self.output_base / 'external/abseil-cpp+'}", cpp_args)
        self.assertIn(str(self.output_base / "external/protobuf+/src"), cpp_args)
        self.assertIn(str(self.output_base / "external/protobuf+/third_party/utf8_range"), cpp_args)
        self.assertIn(str(self.ws / "xla/pkg"), cpp_args)
        self.assertIn(str(self.ws / "xla/pkg/foo.cc"), cpp_args)
        if os.sys.platform == "darwin":
            self.assertIn("/Fake/MacOSX.sdk", cpp_args)
            self.assertIn("-F/Fake/Dev/Frameworks", cpp_args)

        c_entry = by_file[str(self.ws / "xla/pkg/plain.c")]
        self.assertEqual(c_entry["arguments"][0], "clang")

        ext_entry = by_file[str(self.output_base / "external/ext_repo/lib.cc")]
        self.assertEqual(ext_entry["arguments"][0], "/usr/bin/g++")
        self.assertIn(str(self.output_base / "external/ext_repo/lib.cc"), ext_entry["arguments"])

        gen_entry = by_file[str(self.execroot / "bazel-out/darwin_arm64-opt/bin/xla/pkg/gen.pb.cc")]
        self.assertIn(str(self.execroot / "bazel-out/darwin_arm64-opt/bin/xla/pkg/gen.pb.cc"), gen_entry["arguments"])

        # Every bazel invocation passes --noannounce_rc, and aquery passes --include_artifacts=false
        for call in self.logged_calls():
            self.assertIn("--noannounce_rc", call)
            if call[0] == "aquery":
                self.assertIn("--include_artifacts=false", call)

    def test_prefers_target_config_over_exec_config_for_duplicate_source(self) -> None:
        actions = [
            {
                "mnemonic": "CppCompile",
                "arguments": [
                    "clang++",
                    "-DTARGET_CFG=1",
                    "-c",
                    "xla/foo.cc",
                    "-o",
                    "bazel-out/darwin_arm64-opt/bin/xla/_objs/foo/foo.o",
                ],
            },
            {
                "mnemonic": "CppCompile",
                "arguments": [
                    "clang++",
                    "-DEXEC_CFG=1",
                    "-c",
                    "xla/foo.cc",
                    "-o",
                    "bazel-out/darwin_arm64-opt-exec-ST-abc123/bin/xla/_objs/foo/foo.o",
                ],
            },
        ]
        install_fake_bazel(
            self.fake_bin,
            execroot=self.execroot,
            output_base=self.output_base,
            aquery_map={"//xla:all": (0, {"actions": actions})},
        )
        res = run_cli(["//xla:all"], cwd=self.ws, env=make_env(self.fake_bin))
        self.assertEqual(res.returncode, 0, res.stderr)
        cdb = json.loads((self.ws / "compile_commands.json").read_text(encoding="utf-8"))
        self.assertEqual(len(cdb), 1)
        self.assertIn("-DTARGET_CFG=1", cdb[0]["arguments"])
        self.assertNotIn("-DEXEC_CFG=1", cdb[0]["arguments"])

    def test_subdir_with_build_scopes_to_current_package_and_dash_r_recurses(self) -> None:
        pkg = self.ws / "xla"
        pkg.mkdir()
        (pkg / "BUILD").write_text("", encoding="utf-8")
        install_fake_bazel(
            self.fake_bin,
            execroot=self.execroot,
            output_base=self.output_base,
            aquery_map={
                "//xla:all": (
                    0,
                    {"actions": [{"mnemonic": "CppCompile", "arguments": ["clang++", "-c", "xla/shape.cc"]}]},
                ),
                "//xla/...": (
                    0,
                    {"actions": [{"mnemonic": "CppCompile", "arguments": ["clang++", "-c", "xla/hlo/a.cc"]}]},
                ),
            },
            log_file=self.log,
        )
        res = run_cli([], cwd=pkg, env=make_env(self.fake_bin))
        self.assertEqual(res.returncode, 0, res.stderr)
        res_r = run_cli(["-r"], cwd=pkg, env=make_env(self.fake_bin))
        self.assertEqual(res_r.returncode, 0, res_r.stderr)
        aquery_calls = [c for c in self.logged_calls() if c[0] == "aquery"]
        self.assertEqual(len(aquery_calls), 2)
        self.assertIn('mnemonic("CppCompile", //xla:all)', aquery_calls[0])
        self.assertIn('mnemonic("CppCompile", //xla/...)', aquery_calls[1])

    def test_subdir_without_build_scopes_to_exact_subdir_not_parent_build(self) -> None:
        (self.ws / "xla").mkdir()
        (self.ws / "xla" / "BUILD").write_text("", encoding="utf-8")
        hlo = self.ws / "xla" / "hlo"
        hlo.mkdir()
        install_fake_bazel(
            self.fake_bin,
            execroot=self.execroot,
            output_base=self.output_base,
            aquery_map={
                "//xla/hlo/...": (
                    0,
                    {"actions": [{"mnemonic": "CppCompile", "arguments": ["clang++", "-c", "xla/hlo/a.cc"]}]},
                )
            },
            log_file=self.log,
        )
        res = run_cli([], cwd=hlo, env=make_env(self.fake_bin))
        self.assertEqual(res.returncode, 0, res.stderr)
        aquery_calls = [c for c in self.logged_calls() if c[0] == "aquery"]
        self.assertEqual(len(aquery_calls), 1)
        self.assertIn('mnemonic("CppCompile", //xla/hlo/...)', aquery_calls[0])

    def test_exclusion_targets_use_set_difference_syntax(self) -> None:
        install_fake_bazel(
            self.fake_bin,
            execroot=self.execroot,
            output_base=self.output_base,
            aquery_map={
                "//xla/hlo/... - //xla/hlo/tools/...": (
                    0,
                    {"actions": [{"mnemonic": "CppCompile", "arguments": ["clang++", "-c", "xla/hlo/a.cc"]}]},
                )
            },
            log_file=self.log,
        )
        res = run_cli(["//xla/hlo/...", "-//xla/hlo/tools/..."], cwd=self.ws, env=make_env(self.fake_bin))
        self.assertEqual(res.returncode, 0, res.stderr)
        aquery_calls = [c for c in self.logged_calls() if c[0] == "aquery"]
        self.assertIn('mnemonic("CppCompile", //xla/hlo/... - //xla/hlo/tools/...)', aquery_calls[0])

    def test_header_only_file_falls_back_to_enclosing_package(self) -> None:
        pkg = self.ws / "xla" / "hlo" / "ir"
        pkg.mkdir(parents=True)
        (pkg / "BUILD").write_text("", encoding="utf-8")
        hdr = pkg / "ptrvec.h"
        hdr.write_text("#pragma once\n", encoding="utf-8")

        install_fake_bazel(
            self.fake_bin,
            execroot=self.execroot,
            output_base=self.output_base,
            query_map={"ptrvec.h": "//xla/hlo/ir:ptrvec"},
            aquery_map={
                "//xla/hlo/ir:ptrvec": (0, {"actions": []}),
                "//xla/hlo/ir:all": (
                    0,
                    {"actions": [{"mnemonic": "CppCompile", "arguments": ["clang++", "-c", "xla/hlo/ir/hlo.cc"]}]},
                ),
            },
            log_file=self.log,
        )
        res = run_cli(["--file", str(hdr)], cwd=pkg, env=make_env(self.fake_bin))
        self.assertEqual(res.returncode, 0, res.stderr)
        cdb = json.loads((self.ws / "compile_commands.json").read_text(encoding="utf-8"))
        self.assertEqual([e["file"] for e in cdb], [str(self.ws / "xla/hlo/ir/hlo.cc")])

    def test_keep_going_writes_valid_entries_on_partial_failure_and_fails_on_total_failure(self) -> None:
        install_fake_bazel(
            self.fake_bin,
            execroot=self.execroot,
            output_base=self.output_base,
            aquery_map={
                "//partial/...": (
                    1,
                    {"actions": [{"mnemonic": "CppCompile", "arguments": ["clang++", "-c", "xla/ok.cc"]}]},
                ),
                "//broken/...": (1, {"actions": []}),
            },
        )
        env = make_env(self.fake_bin)
        res_ok = run_cli(["//partial/..."], cwd=self.ws, env=env)
        self.assertEqual(res_ok.returncode, 0, res_ok.stderr)
        self.assertEqual(len(json.loads((self.ws / "compile_commands.json").read_text(encoding="utf-8"))), 1)

        res_fail = run_cli(["//broken/..."], cwd=self.ws, env=env)
        self.assertNotEqual(res_fail.returncode, 0)
        # Existing compile_commands.json must remain intact on failure
        self.assertEqual(len(json.loads((self.ws / "compile_commands.json").read_text(encoding="utf-8"))), 1)

    def test_incremental_merge_fresh_and_corrupt_json_recovery(self) -> None:
        install_fake_bazel(
            self.fake_bin,
            execroot=self.execroot,
            output_base=self.output_base,
            aquery_map={
                "//pkg_a:all": (
                    0,
                    {"actions": [{"mnemonic": "CppCompile", "arguments": ["clang++", "-c", "pkg_a/a.cc"]}]},
                ),
                "//pkg_b:all": (
                    0,
                    {"actions": [{"mnemonic": "CppCompile", "arguments": ["clang++", "-c", "pkg_b/b.cc"]}]},
                ),
            },
        )
        env = make_env(self.fake_bin)
        (self.ws / "compile_commands.json").write_text("{corrupt json", encoding="utf-8")

        self.assertEqual(run_cli(["//pkg_a:all"], cwd=self.ws, env=env).returncode, 0)
        self.assertEqual(run_cli(["//pkg_b:all"], cwd=self.ws, env=env).returncode, 0)
        merged = json.loads((self.ws / "compile_commands.json").read_text(encoding="utf-8"))
        self.assertEqual(
            sorted(e["file"] for e in merged),
            sorted([str(self.ws / "pkg_a/a.cc"), str(self.ws / "pkg_b/b.cc")]),
        )

        self.assertEqual(run_cli(["--fresh", "//pkg_b:all"], cwd=self.ws, env=env).returncode, 0)
        fresh = json.loads((self.ws / "compile_commands.json").read_text(encoding="utf-8"))
        self.assertEqual([e["file"] for e in fresh], [str(self.ws / "pkg_b/b.cc")])

    def test_bazelisk_only_environment_and_missing_info_keys(self) -> None:
        install_fake_bazel(
            self.fake_bin,
            name="bazelisk",
            execroot=self.execroot,
            output_base=self.output_base,
            aquery_map={
                "//pkg:all": (
                    0,
                    {"actions": [{"mnemonic": "CppCompile", "arguments": ["g++", "-c", "pkg/a.cc"]}]},
                )
            },
        )
        res = run_cli(["//pkg:all"], cwd=self.ws, env=make_env(self.fake_bin))
        self.assertEqual(res.returncode, 0, res.stderr)

        # Missing execution_root/output_base in bazel info exits cleanly without KeyError traceback
        install_fake_bazel(
            self.fake_bin,
            name="bazelisk",
            execroot=self.execroot,
            output_base=self.output_base,
            omit_info_keys=True,
        )
        res_bad = run_cli(["//pkg:all"], cwd=self.ws, env=make_env(self.fake_bin))
        self.assertNotEqual(res_bad.returncode, 0)
        self.assertNotIn("Traceback", res_bad.stderr)

    def test_missing_bazel_falls_back_to_zero_dep_scanner(self) -> None:
        pkg = self.ws / "xla" / "hlo"
        pkg.mkdir(parents=True)
        (pkg / "foo.h").write_text("#pragma once\nint foo_val();\n", encoding="utf-8")
        (pkg / "foo.cc").write_text('#include "xla/hlo/foo.h"\nint foo_val() { return 42; }\n', encoding="utf-8")
        (pkg / "plain.c").write_text("int c_val(void) { return 1; }\n", encoding="utf-8")
        tp = self.ws / "third_party" / "mylib" / "include"
        tp.mkdir(parents=True)
        (tp / "mylib.h").write_text("#pragma once\ninline int mylib_v() { return 7; }\n", encoding="utf-8")

        res = run_cli([], cwd=pkg, env=make_env(self.fake_bin))
        self.assertEqual(res.returncode, 0, res.stderr)
        cdb = json.loads((self.ws / "compile_commands.json").read_text(encoding="utf-8"))
        by_file = {e["file"]: e for e in cdb}
        self.assertIn(str(pkg / "foo.cc"), by_file)
        self.assertIn(str(pkg / "plain.c"), by_file)

        cpp_args = by_file[str(pkg / "foo.cc")]["arguments"]
        self.assertIn("-std=c++20", cpp_args)
        self.assertIn(f"-I{self.ws}", cpp_args)
        self.assertIn(f"-I{tp}", cpp_args)

        c_args = by_file[str(pkg / "plain.c")]["arguments"]
        self.assertNotIn("-std=c++20", c_args)

        # Verify real clangd parses foo.cc cleanly using the zero-dep compile_commands.json
        if shutil.which("clangd"):
            chk = subprocess.run(
                ["clangd", f"--compile-commands-dir={self.ws}", f"--check={pkg / 'foo.cc'}"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertEqual(chk.returncode, 0, chk.stderr)
            self.assertIn("0 errors", chk.stderr)


class TestClspStartCMakeMesonMake(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.fake_bin = self.root / "bin"
        self.fake_bin.mkdir()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_cmake_nested_subdir_custom_build_and_extra_args(self) -> None:
        repo = self.root / "my repo"
        sub = repo / "sub"
        deep = sub / "src" / "inner"
        deep.mkdir(parents=True)
        (repo / ".git").mkdir()
        (sub / "CMakeLists.txt").write_text("cmake_minimum_required(VERSION 3.16)\n", encoding="utf-8")

        log = self.root / "cmake.log"
        write_executable(
            self.fake_bin / "cmake",
            f"""#!{os.sys.executable}
import json, sys
from pathlib import Path
argv = sys.argv[1:]
Path({str(log)!r}).write_text(json.dumps(argv))
b = Path(argv[argv.index("-B") + 1])
b.mkdir(parents=True, exist_ok=True)
(b / "compile_commands.json").write_text("[]")
""",
        )
        res = run_cli(
            ["-B", str(sub / "build-debug"), "--", "-GNinja", "-DCMAKE_BUILD_TYPE=Debug"],
            cwd=deep,
            env=make_env(self.fake_bin),
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        argv = json.loads(log.read_text(encoding="utf-8"))
        self.assertEqual(argv[argv.index("-S") + 1], str(sub))
        self.assertEqual(argv[argv.index("-B") + 1], str(sub / "build-debug"))
        self.assertIn("-DCMAKE_EXPORT_COMPILE_COMMANDS=ON", argv)
        self.assertIn("-GNinja", argv)
        self.assertIn("-DCMAKE_BUILD_TYPE=Debug", argv)

    def test_cmake_real_binary_when_available(self) -> None:
        if not shutil.which("cmake"):
            self.skipTest("cmake not installed")
        proj = self.root / "real_cmake"
        (proj / "src").mkdir(parents=True)
        (proj / ".git").mkdir()
        (proj / "CMakeLists.txt").write_text(
            "cmake_minimum_required(VERSION 3.16)\nproject(t LANGUAGES CXX)\nadd_executable(t src/main.cpp)\n",
            encoding="utf-8",
        )
        (proj / "src" / "main.cpp").write_text("int main() { return 0; }\n", encoding="utf-8")
        res = run_cli([], cwd=proj / "src", env=make_env(self.fake_bin, include_system=True))
        self.assertEqual(res.returncode, 0, res.stderr)
        cdb = json.loads((proj / "build" / "compile_commands.json").read_text(encoding="utf-8"))
        self.assertEqual(len(cdb), 1)
        self.assertEqual(Path(cdb[0]["file"]).resolve(), (proj / "src" / "main.cpp").resolve())

    def test_mixed_bazel_and_cmake_repo_override_with_dash_S(self) -> None:
        repo = self.root / "mixed"
        (repo / ".git").mkdir(parents=True)
        (repo / "MODULE.bazel").write_text("", encoding="utf-8")
        sub = repo / "llvm"
        sub.mkdir()
        (sub / "CMakeLists.txt").write_text("", encoding="utf-8")
        write_executable(
            self.fake_bin / "cmake",
            f"""#!{os.sys.executable}
import sys
from pathlib import Path
argv = sys.argv[1:]
b = Path(argv[argv.index("-B") + 1])
b.mkdir(parents=True, exist_ok=True)
(b / "compile_commands.json").write_text("[]")
""",
        )
        res = run_cli(["-S", str(sub)], cwd=repo, env=make_env(self.fake_bin))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue((sub / "build" / "compile_commands.json").is_file())

    def test_meson_setup_reconfigure_and_missing_output_error(self) -> None:
        proj = self.root / "meson_proj"
        proj.mkdir()
        (proj / "meson.build").write_text("project('t', 'cpp')\n", encoding="utf-8")
        log = self.root / "meson.log"

        # Case 1: Meson succeeds without creating compile_commands.json -> must exit non-zero
        write_executable(self.fake_bin / "meson", "#!/bin/sh\nexit 0\n")
        res_missing = run_cli([], cwd=proj, env=make_env(self.fake_bin))
        self.assertNotEqual(res_missing.returncode, 0)

        # Case 2: Meson creates compile_commands.json + coredata.dat, second run passes --reconfigure
        write_executable(
            self.fake_bin / "meson",
            f"""#!{os.sys.executable}
import json, sys
from pathlib import Path
argv = sys.argv[1:]
with open({str(log)!r}, "a", encoding="utf-8") as f:
    f.write(json.dumps(argv) + "\\n")
b = Path(argv[-1])
(b / "meson-private").mkdir(parents=True, exist_ok=True)
(b / "meson-private" / "coredata.dat").write_text("ok")
(b / "compile_commands.json").write_text("[]")
""",
        )
        self.assertEqual(run_cli([], cwd=proj, env=make_env(self.fake_bin)).returncode, 0)
        self.assertEqual(run_cli([], cwd=proj, env=make_env(self.fake_bin)).returncode, 0)
        calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertNotIn("--reconfigure", calls[0])
        self.assertIn("--reconfigure", calls[1])

    def test_make_compiledb_bear_append_empty_error_and_dash_S(self) -> None:
        proj = self.root / "make_proj"
        proj.mkdir()
        (proj / "GNUmakefile").write_text("all:\n\t@true\n", encoding="utf-8")

        # 1. Neither compiledb nor bear installed -> zero-dep scanner generates compile_commands.json
        (proj / "main.cpp").write_text("int main() { return 0; }\n", encoding="utf-8")
        res_none = run_cli(["-S", str(proj)], cwd=self.root, env=make_env(self.fake_bin))
        self.assertEqual(res_none.returncode, 0, res_none.stderr)
        cdb_scan = json.loads((proj / "compile_commands.json").read_text(encoding="utf-8"))
        self.assertEqual([e["file"] for e in cdb_scan], [str(proj / "main.cpp")])
        (proj / "compile_commands.json").unlink()

        # 2. bear-only: writes empty [] when up to date -> exits non-zero with make -B hint
        log = self.root / "bear.log"
        write_executable(
            self.fake_bin / "bear",
            f"""#!{os.sys.executable}
import json, sys
from pathlib import Path
argv = sys.argv[1:]
with open({str(log)!r}, "a", encoding="utf-8") as f:
    f.write(json.dumps(argv) + "\\n")
if "--append" not in argv:
    Path("compile_commands.json").write_text("[]")
""",
        )
        res_empty = run_cli(["-S", str(proj)], cwd=self.root, env=make_env(self.fake_bin))
        self.assertNotEqual(res_empty.returncode, 0)
        self.assertIn("make -B", res_empty.stderr)

        # 3. bear-only with existing compile_commands.json -> passes --append and preserves entries
        existing = [{"directory": str(proj), "command": "clang++ a.cpp", "file": str(proj / "a.cpp")}]
        (proj / "compile_commands.json").write_text(json.dumps(existing), encoding="utf-8")
        res_keep = run_cli([], cwd=proj, env=make_env(self.fake_bin))
        self.assertEqual(res_keep.returncode, 0, res_keep.stderr)
        calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertIn("--append", calls[-1])

        # 4. compiledb preferred over bear (dry-run -n)
        cdb_log = self.root / "compiledb.log"
        write_executable(
            self.fake_bin / "compiledb",
            f"""#!{os.sys.executable}
import json, sys
from pathlib import Path
Path({str(cdb_log)!r}).write_text(json.dumps(sys.argv[1:]))
Path("compile_commands.json").write_text(json.dumps([{{"directory": ".", "command": "g++ a.cpp", "file": "a.cpp"}}]))
""",
        )
        res_cdb = run_cli([], cwd=proj, env=make_env(self.fake_bin))
        self.assertEqual(res_cdb.returncode, 0, res_cdb.stderr)
        self.assertIn("-n", json.loads(cdb_log.read_text(encoding="utf-8")))

    def test_no_build_system_with_sources_uses_scanner_and_empty_dir_exits_cleanly(self) -> None:
        empty = self.root / "empty"
        empty.mkdir()
        (empty / ".git").mkdir()
        res = run_cli([], cwd=empty, env=make_env(self.fake_bin))
        self.assertNotEqual(res.returncode, 0)
        self.assertNotIn("Traceback", res.stderr)

        plain = self.root / "plain_cpp"
        (plain / "include").mkdir(parents=True)
        (plain / "src").mkdir(parents=True)
        (plain / ".git").mkdir()
        (plain / "include" / "a.h").write_text("#pragma once\nint a();\n", encoding="utf-8")
        (plain / "src" / "a.cpp").write_text('#include "a.h"\nint a() { return 1; }\n', encoding="utf-8")
        res2 = run_cli([], cwd=plain / "src", env=make_env(self.fake_bin))
        self.assertEqual(res2.returncode, 0, res2.stderr)
        cdb = json.loads((plain / "compile_commands.json").read_text(encoding="utf-8"))
        self.assertEqual([e["file"] for e in cdb], [str(plain / "src" / "a.cpp")])
        self.assertIn(f"-I{plain / 'include'}", cdb[0]["arguments"])

    def test_mixed_bazel_and_cmake_falls_back_to_cmake_when_bazel_missing(self) -> None:
        repo = self.root / "mixed_fallback"
        (repo / ".git").mkdir(parents=True)
        (repo / "MODULE.bazel").write_text("", encoding="utf-8")
        (repo / "CMakeLists.txt").write_text("", encoding="utf-8")
        write_executable(
            self.fake_bin / "cmake",
            f"""#!{os.sys.executable}
import sys
from pathlib import Path
argv = sys.argv[1:]
b = Path(argv[argv.index("-B") + 1])
b.mkdir(parents=True, exist_ok=True)
(b / "compile_commands.json").write_text("[]")
""",
        )
        res = run_cli([], cwd=repo, env=make_env(self.fake_bin))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue((repo / "build" / "compile_commands.json").is_file())

    def test_cs_symlink_works_across_shells(self) -> None:
        cs_bin = REPO_ROOT / "tools" / ".local" / "bin" / "cs"
        self.assertTrue(cs_bin.is_symlink(), f"expected symlink at {cs_bin}")
        env = os.environ.copy()
        env["PATH"] = f"{cs_bin.parent}:{env.get('PATH', '')}"
        tested = 0
        for shell in ("/bin/sh", "/bin/bash", "/bin/zsh", "/bin/csh", "/bin/tcsh"):
            if not Path(shell).exists():
                continue
            tested += 1
            res = subprocess.run([shell, "-c", "cs --help"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            self.assertEqual(res.returncode, 0, f"{shell} failed: {res.stderr}")
            self.assertIn("compile_commands.json", res.stdout)
        self.assertGreaterEqual(tested, 3)


if __name__ == "__main__":
    unittest.main()
