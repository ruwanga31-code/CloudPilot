# CloudPilot

CloudPilot is a local dashboard for Amazon EC2. Search instances by name, ID or public IP, filter by state, and copy public addresses. Designed for Windows and Ubuntu.

**v0.3.0 preview** · [MIT license](LICENSE) · [Contributing](CONTRIBUTING.md)

| Mode | What you see | What Start and Stop do |
| --- | --- | --- |
| Offline demo | Three fictional PCs | Change the current page only |
| AWS profile | Instances in the selected account and region | Disabled |
| AWS profile with `--control` | Same inventory | Request a real change after confirmation |

Live AWS behavior has not been verified. Test with a non-production account first.

## Fleet controls

- Search by name, ID, IP, platform, instance type or availability zone. Sort by name or attached EBS capacity. Export the filtered inventory to CSV. Keep downloaded inventories private.
- Select up to 20 eligible instances in the same state to start, stop or reboot. Review every ID before confirming. A state mismatch on refresh rejects the batch before submission. AWS operations are asynchronous. Check each result after refreshing.
- Open **Manage** for private IP, security group IDs, disk type and encryption. RAM and default vCPU count are instance type specifications. EBS totals count attached provisioned capacity per PC, including shared disks on each attached PC. They do not measure free space or utilization.
- Download a Windows RDP shortcut or copy a Linux SSH command for a running PC with a public IPv4 address. Check the destination before connecting. Supply your own credentials and verify your Linux username. These shortcuts leave firewall rules unchanged.
- Rename updates the EC2 Name tag. **Back up disks** requests a multi-volume EBS snapshot set for one PC, including its boot volume. Quiesce applications first. Snapshot storage may incur charges. Verify completion in the EC2 console using the returned IDs. Restore and deletion are outside this preview.
- Session activity shows recent requests in this tab. Disconnect or reload to clear it. It is not a permanent audit log.

## Try offline

Extract the ZIP and open CloudPilot.html in a browser. All PCs and IPs are fictional. Reload to reset. No account or installation required.

## Connect to AWS

Use Python 3.10+ and a named AWS profile configured locally with temporary credentials. Sign in first if using IAM Identity Center. Never paste credentials into the HTML or commit them to Git. Run from this folder on a trusted single-user PC.

Windows PowerShell

    py -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe cloudpilot.py

Ubuntu

    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python cloudpilot.py

Select your local profile and region in the dashboard. Mumbai is the default. Click **Connect AWS** to load your EC2 inventory. Use **SSO login & connect** to renew an IAM Identity Center session with AWS CLI v2. Complete the AWS browser prompt, then return to CloudPilot.

If the profile list is empty, set up a [named AWS profile](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-profiles.html) and restart CloudPilot. For IAM Identity Center use `aws configure sso` with the details from your organization. A console sign-in alone does not create a local profile.

While the tab is visible, automatic refresh runs every 30 seconds unless unchecked. **Disconnect** clears the active client for this server. It leaves your AWS CLI session intact. Reload any other open dashboard tabs to clear stale data. To select another region, disconnect and reconnect.

Optional direct launch with an existing profile, from an activated virtual environment

    python cloudpilot.py --profile myprofile --region ap-south-1

 The local server opens in your browser. Stop it with Ctrl+C. View one region per launch. The dashboard requests STS GetCallerIdentity and EC2 DescribeInstances. Start with read-only access.

Optional hardware details use `ec2:DescribeInstanceTypes` and `ec2:DescribeVolumes`. Missing metadata appears as a dash. For reboot, rename or backup, grant only the corresponding actions on intended resources. These are `ec2:RebootInstances`, `ec2:CreateTags` (restrict to the Name key) and `ec2:CreateSnapshots`. Avoid broad administrator policies.

For start and stop, grant ec2:StartInstances and ec2:StopInstances only on intended instance ARNs and append --control to the launch command. The flag enables all supported writes allowed by IAM. Verify the account, region and instance ID before confirming. Use only standalone EBS-backed instances. Starting can incur charges. Stopping interrupts sessions and may lose instance-store data. Storage charges can continue. Refresh to check state and public IP. No termination or disk deletion feature.

## Development

Run these offline checks with Python 3.10+ and Node.js 20+ from the project root. Neither test suite needs AWS credentials.

    python -m unittest -v
    node test_demo.cjs

The Python tests use a mock EC2 client and a loopback HTTP server. The JavaScript tests simulate the demo interface. See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow.

## Updates and roadmap

For manual upgrades unpack into a new folder and repeat setup. Profiles remain outside the app. Check changes before enabling control.

Scheduling and billing alerts remain planned. No automatic software updates or native installers yet.
