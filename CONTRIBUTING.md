# Contributing to CloudPilot

Start with the offline demo. Use fictional names and reserved documentation addresses in examples. Keep credentials, account IDs, RDP files, private keys and screenshots of real inventories out of commits and issue reports.

1. Create a branch for one fix or feature.
2. Edit CloudPilot.html for UI changes or the Fleet class in cloudpilot.py for EC2 behavior.
3. Add a regression test. Keep the default AWS mode read-only and check permissions on the server for every write.
4. Run both test commands in the README. Open the demo in a browser and check the changed behavior.
5. Review the staged diff. In the pull request, describe the behavior, test results and any new IAM permissions.

For bug reports, include your OS, browser, Python version, steps to reproduce and expected result. Report security issues privately to the repository owner.
