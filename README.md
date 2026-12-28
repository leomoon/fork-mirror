# Fork mirror

This private repository runs a daily GitHub Actions workflow that fast forwards the default branches of 35 `leomoon` forks from their parents: 26 under `storytold`, `OCTR-NitroFueled-PC` under `Ryu7w7`, `Ryty` under `aarvsn`, `AnyPS5` under `boykopovar`, `mailcraft` under `UCS-Care-Group`, and five more listed in `mirror.py`. Target forks are named `mirror_<upstream-name>`. It copies GitHub Releases published on or after 2026-10-10 00:00 UTC, including their attached assets, into the matching forks. Scheduled runs check releases from the previous 14 days and any incomplete draft release; older releases are excluded unless a full reconciliation is run manually.

When adding a mirror, create or reuse `leomoon/mirror_<upstream-name>`, not `leomoon/<upstream-name>`. Add the unprefixed upstream name to `REPOSITORIES`; `mirror_repo()` adds the required target prefix. Add a `PARENTS` entry whenever the upstream is not `storytold/<upstream-name>`.

Only stable releases are copied, including during full reconciliations and draft recovery. Upstream drafts, GitHub prereleases, and releases whose tags or titles indicate nightly, alpha, beta, RC, preview, development, snapshot, canary, experimental, test, unstable, or untagged builds are skipped. Previously mirrored releases are retained.

The workflow runs at 10:17 UTC and can also be started from the Actions tab. It uses the `MIRROR_TOKEN` repository secret to write to the forks. A failed run leaves any partly copied release as a draft and retries it on the next run. Default branches are force-synced, so any fork-only commits on them are discarded to keep every mirror identical to its upstream.

GitHub Actions is disabled in the 35 target forks so mirrored pushes and releases do not run their CI, build, or Pages workflows. Keep Actions enabled in this automation repository. Re-enable Actions in a fork if it needs its own checks or publishing workflows.

Run `gh workflow run mirror.yml -R leomoon/fork-mirror` to start a recent-release run manually. Add `-f full_reconciliation=true` to copy every release since the cutoff. Check `gh run list -R leomoon/fork-mirror --workflow mirror.yml` for results. Update the cutoff timestamp or recent-release window in `.github/workflows/mirror.yml` if the desired release window changes.
