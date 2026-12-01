# CI notes

- Jenkins runs on one server that Sam maintains. Sam leaves in March.
- Builds take 14 minutes on Jenkins. A trial on GitHub Actions took about 9 minutes.
- GitHub Actions would cost about 40 USD a month at our usage.
- Three pipelines use custom Jenkins plugins (artifact signing, the license scan, the nightly data load). No Actions equivalent exists; nobody has estimated replacing them.
