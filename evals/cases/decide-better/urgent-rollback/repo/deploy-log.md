# Staging deploy log

- 08:41 Build 412 (yesterday's) running on staging, demo flow checked by Priya: OK.
- 09:20 Build 413 deployed: adds the new export button.
- 09:24 Build 413 health check failed: export service cannot reach the queue (connection refused).
- 09:25 Rollback to 412 is one command: `deploy rollback 412`, about 2 minutes.
- 09:26 A hotfix for 413 needs a queue config change and a rebuild, about 25 minutes, not yet tried.

The client demo is at 09:40 and shows the login, the dashboard and the monthly report. The export button is not in the demo script.
