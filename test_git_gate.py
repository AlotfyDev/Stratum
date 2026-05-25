import sys, os, tempfile, subprocess
from pathlib import Path
sys.path.insert(0, r"D:\Agent_Skills\GitNexus\gitnexus\docs\File_System_Layered_Graph")

# 1. GitDetector in non-git directory
from adapters.cache._detector import GitDetector, GitIntegrationConfig, GitAvailability

tmpdir = tempfile.mkdtemp()
avail = GitDetector.check(tmpdir)
assert avail == GitAvailability.NOT_AVAILABLE
print(f"[PASS] GitDetector: no git repo -> {avail.value}")

# 2. GitDetector.select_mode
config = GitIntegrationConfig(enabled=True, mode="auto")
mode = GitDetector.select_mode(GitAvailability.NOT_AVAILABLE, config)
assert mode == "off"
mode2 = GitDetector.select_mode(GitAvailability.CLI_AVAILABLE, config)
assert mode2 == "diff"
print(f"[PASS] select_mode: NOT_AVAILABLE->{mode}, CLI_AVAILABLE->{mode2}")

# 3. GitDetector.get_head_commit in a temp git repo
git_tmp = tempfile.mkdtemp()
subprocess.run(["git", "init"], cwd=git_tmp, capture_output=True)
subprocess.run(["git", "config", "user.email", "test@test.com"], cwd=git_tmp, capture_output=True)
subprocess.run(["git", "config", "user.name", "Test"], cwd=git_tmp, capture_output=True)
Path(os.path.join(git_tmp, "test.txt")).write_text("hello")
subprocess.run(["git", "add", "."], cwd=git_tmp, capture_output=True)
subprocess.run(["git", "commit", "-m", "init"], cwd=git_tmp, capture_output=True)

commit = GitDetector.get_head_commit(git_tmp)
assert commit is not None
assert len(commit) == 40
print(f"[PASS] get_head_commit: {commit[:8]}")

branch = GitDetector.get_current_branch(git_tmp)
assert branch == "master" or branch == "main"
print(f"[PASS] get_current_branch: {branch}")

# 4. GitCommitGate with CacheManager
from adapters.cache import CacheManager, CacheConfig
from adapters.cache._stages.git_gate import GitCommitGate, is_pipeline_skippable, _GitCommitUnit

cm = CacheManager(config=CacheConfig(node_cache_seed_on_init=False))
gate = GitCommitGate(cm, git_tmp)

# First run (no previous commit) - should NOT skip
payload = gate.execute({"source": git_tmp})
assert not is_pipeline_skippable(payload)
assert payload.get("git_commit") == commit
print("[PASS] First run - commit stored, pipeline runs")

# Second run (same commit) - should skip
payload2 = gate.execute({"source": git_tmp})
assert is_pipeline_skippable(payload2)
print("[PASS] Second run - HEAD unchanged, pipeline skipped")

# Verify commit persisted after first run
stored_mid = cm.run_state.get_metadata(_GitCommitUnit.COMMIT_KEY)
assert stored_mid == commit
print(f"[PASS] Commit persisted after second run: {stored_mid[:8]}")

# Third run with NEW commit
Path(os.path.join(git_tmp, "new.txt")).write_text("new content")
subprocess.run(["git", "add", "."], cwd=git_tmp, capture_output=True)
subprocess.run(["git", "commit", "-m", "second"], cwd=git_tmp, capture_output=True)
new_commit = GitDetector.get_head_commit(git_tmp)
assert new_commit != commit

payload3 = gate.execute({"source": git_tmp})
assert not is_pipeline_skippable(payload3)
assert payload3.get("git_commit") == new_commit
print(f"[PASS] Third run - new commit {new_commit[:8]}, pipeline runs")

# 5. GitCommitGate in non-git directory (fallback)
cm2 = CacheManager(config=CacheConfig(node_cache_seed_on_init=False))
gate2 = GitCommitGate(cm2, tmpdir)  # tmpdir is NOT a git repo
payload4 = gate2.execute({"source": tmpdir})
assert "git_skip_pipeline" in payload4
assert payload4["git_mode"] == "off"
print(f"[PASS] Non-git directory: mode={payload4['git_mode']}")

# 6. RunStateStore persistence of new commit after third run
stored_new = cm.run_state.get_metadata(_GitCommitUnit.COMMIT_KEY)
assert stored_new == new_commit
print(f"[PASS] New commit persisted in RunStateStore: {stored_new[:8]}")

# Cleanup
import shutil
import stat

def _on_rm_error(func, path, exc_info):
    os.chmod(path, stat.S_IWRITE)
    func(path)

shutil.rmtree(tmpdir, onerror=_on_rm_error)
shutil.rmtree(git_tmp, onerror=_on_rm_error)

print()
print("=== ALL G-01 + G-02 TESTS PASSED ===")
