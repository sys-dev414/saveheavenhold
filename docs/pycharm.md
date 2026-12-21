# Fresh installation in PyCharm on Windows

Use this setup for a Windows source checkout with a prepared [offline content pack](offline-content.md). The launcher and PyCharm normally use separate accounts and data directories. A Git pull updates the code only.

1. Clone the repository into a new folder under your `PycharmProjects` directory.
   Open that folder in PyCharm. If Git reports an issuer-certificate error on a
   Windows machine using HTTPS inspection, this clone command uses the Windows
   certificate store without disabling TLS verification:

   ```sh
   git -c http.sslBackend=schannel clone https://github.com/yagoaresarmesto/saveheavenhold.git
   ```

   From inside that clone, `git config http.sslBackend schannel` retains that
   choice for its future Git operations. This changes only that repository.

2. In PyCharm's terminal, from the repository root, create the local environment:

   ```powershell
   py -3.11 -m venv .venv
   .\.venv\Scripts\python.exe --version
   ```

3. Open Settings, search for **Python Interpreter**, and choose **Add Interpreter
   > Add Local Interpreter > Select existing**. Select
   `<project>\.venv\Scripts\python.exe`. Apply the setting. The executable is
   an existing interpreter, not a directory in which to generate another one.

4. Put the manifest and all matching ZIP parts in [`local/downloads/`](../local/downloads/README.md). Import into a new or empty directory. If you have already imported the matching pack, run just the second command.

   ```powershell
   .\.venv\Scripts\python.exe -m guardian_tales content import --manifest local/downloads/content-manifest.json --output local/client-data
   .\.venv\Scripts\python.exe -m guardian_tales content check --data-dir local/client-data
   ```

5. [Restore the account](../README.md#2-restore-the-account-before-the-first-backend-start) before starting the backend. Keep the original ZIP as a backup. A new empty state directory starts a guest.
6. For a [host-only check](offline-content.md#4-start-the-backend-and-resource-server), use the localhost certificate and services from that guide. To play on MuMu, generate the [Android client certificates](mumu-client.md#2-generate-the-apk-certificate) and use the configurations below.

## Run configurations for MuMu

For each **Python** configuration choose **Module name** `guardian_tales`, the project’s `.venv` interpreter and the repository root as the working directory. Put only the arguments below in **Parameters**. Start the backend and CDN separately.

| Configuration | Parameters |
| --- | --- |
| Game backend | `serve --data-dir local/state --cert-dir local/client-tls --reference-dir local/client-data/reference` |
| Resource CDN | `assets --resource-root local/client-data/resources/files --reference-dir local/client-data/reference --port 18080 --journal local/cdn-requests.jsonl` |
| Standalone dashboard (optional) | `inventory-panel --data-dir local/state --reference-dir local/client-data/reference --open` |

Check [backend health](http://127.0.0.1:17657/health) and [the resource index](http://127.0.0.1:18080/Android.index). Run the [short bridge check and play session](mumu-client.md#4-run-a-short-routing-check-then-the-play-session) in PyCharm’s terminal so you can stop the bridge with Ctrl+C and wait for cleanup. For 3.58.0 add `--client-version 3.58.0` to both commands. If you change the host CDN to 18081, also pass `--cdn-port 18081` to both.

## When the launcher works but PyCharm does not

1. **Check the active process.** Stop the launcher session before testing PyCharm. Check the working directory and interpreter in each configuration. Confirm the expected roster in the [dashboard](dashboard.md) before editing.
2. **Check the content paths.** The backend and dashboard should read the same `reference/`. The CDN should serve the matching `resources/files/`. A bare `serve` can load `local/reference` instead. Compare the client build and import reports for the two installations.
3. **If the game fails before login**, check both expiry dates in **Services**. The packaged launcher renews the root in its own profile. When running from PyCharm, [replace the standalone CA](mumu-client.md#replace-an-expiring-or-expired-ca) if necessary and use the same certificate directory for the backend and bridge.
4. **If sign-in works but one mode fails**, run `content check` as above and compare the files in the two `reference/` folders. An older prepared pack can pass its own checks and still lack a catalog the launcher generated from a newer dump. Keep the original import. Prepare a complete matching set separately and point the services at it together. Keep `local/state/` separate.
5. **Restart and retest.** Restart the affected services and fully reopen the game. If the same action still fails, record the action and rejected route, then check [known limitations](status.md) and [route coverage](reference/route-coverage.md). Keep save files, credentials and keys out of reports.
