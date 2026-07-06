# Release process

1. Ensure the working tree is clean and tests pass.
2. Change the semantic version in the root `VERSION` file.
3. Update release notes and commit the version change.
4. Either run the `Windows installer` GitHub Actions workflow, or build locally on a Windows x64
   release machine:

   ```powershell
   .\scripts\build_release.ps1
   ```

5. Run `scripts\check_repo_clean.ps1`.
6. Verify the generated SHA-256 file.
7. Install on a clean Windows VM and test launch, automatic model download, processing, export,
   shutdown and upgrade.
8. GitHub Actions uploads the installer and checksum to the GitHub Release named `v<VERSION>`. For
   local builds, upload the ignored `release\<version>\` files manually.

## Model download

Release builds do not include model files. BroSnap downloads `buffalo_l.zip` from the official
InsightFace GitHub release when the runtime model is missing:

```text
https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip
```

The backend validates the extracted files before using the model and stores them in
`%LOCALAPPDATA%\BroSnap\models\buffalo_l`. First launch requires internet access unless the model is
already present.

## Updates

A newer NSIS setup replaces application and sidecar binaries. The installer hooks stop an old backend
before replacement. `%LOCALAPPDATA%\BroSnap` is deliberately untouched, and uninstall also preserves it.

On first launch after an update, Alembic checks the database revision. Before changing an existing
schema it copies `brosnap.db` to `backups\`, retains the three newest migration backups, and then upgrades
in place. Never edit or reorder an already-released migration; add a new revision.

Automatic in-app updates are not enabled in this release. Code signing should be added before broad
external distribution.
