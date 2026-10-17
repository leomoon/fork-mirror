# Fork mirror

This private repository runs a daily GitHub Actions workflow that fast forwards the default branches of 21 `leomoon` forks from their parents: 20 under `storytold` and `OCTR-NitroFueled-PC` under `Ryu7w7`. It also copies GitHub Releases published after 2026-10-17 05:11:59 UTC, including their attached assets, into the matching forks. Existing historical releases are intentionally excluded.

The workflow runs at 10:17 UTC and can also be started from the Actions tab. It uses the `MIRROR_TOKEN` repository secret to write to the forks. A failed run leaves any partly copied release as a draft and retries it on the next run. If a fork has independent commits on its default branch, the branch sync reports an error and does not force reset it.

Run `gh workflow run mirror.yml -R leomoon/storytold-fork-mirror` to start a run manually. Check `gh run list -R leomoon/storytold-fork-mirror --workflow mirror.yml` for results. Update the cutoff timestamp in `.github/workflows/mirror.yml` if the desired release window changes.
