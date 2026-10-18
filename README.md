# Fork mirror

This private repository runs a daily GitHub Actions workflow that fast forwards the default branches of 28 `leomoon` forks from their parents: 20 under `storytold`, `OCTR-NitroFueled-PC` under `Ryu7w7`, `Ryty` under `aarvsn`, `AnyPS5` under `boykopovar`, and five more listed in `mirror.py`. It also copies GitHub Releases published on or after 2026-10-10 00:00 UTC, including their attached assets, into the matching forks. Older releases are excluded.

The workflow runs at 10:17 UTC and can also be started from the Actions tab. It uses the `MIRROR_TOKEN` repository secret to write to the forks. A failed run leaves any partly copied release as a draft and retries it on the next run. If a fork has independent commits on its default branch, the branch sync reports an error and does not force reset it.

GitHub Actions is disabled in the 28 target forks so mirrored pushes and releases do not run their CI, build, or Pages workflows. Keep Actions enabled in this automation repository. Re-enable Actions in a fork if it needs its own checks or publishing workflows.

Run `gh workflow run mirror.yml -R leomoon/fork-mirror` to start a run manually. Check `gh run list -R leomoon/fork-mirror --workflow mirror.yml` for results. Update the cutoff timestamp in `.github/workflows/mirror.yml` if the desired release window changes.
