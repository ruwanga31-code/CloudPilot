# CloudPilot

CloudPilot is a local dashboard for Amazon EC2. Search instances by name, ID or public IP, filter by state, and copy public addresses. Designed for Windows and Ubuntu.

**v0.6.0** · [MIT license](LICENSE) · [Contributing](CONTRIBUTING.md)

## Windows quick start

Extract the entire ZIP. Double-click **CloudPilot.html** for a simulated preview with fictional costs. To connect, install Python 3.12 and current AWS CLI v2, then open **CloudPilot-Windows.cmd**. Choose 1 for packages, 2 for browser login, then 3 for read-only or 4 for reviewed changes. The launcher uses the cloudpilot profile in Mumbai. Existing installations must restart the server and reopen the new tab.

## Live controls

| Control | Behavior |
| --- | --- |
| New PC | Choose an OS and x86-64 AMI, VPC, zone, subnet, security group and key from regional lists. Filter instance types by RAM and vCPU. Set gp2 or gp3 size, public IP, disk retention and termination protection. Use your own account's resources in the selected region. Validate firewall and pricing before confirming. |
| Manage / Change type | Select a stopped PC. CPU and RAM change together with instance type. Check compatibility and cost before starting. |
| Disks & backups | Create encrypted gp3 volumes. Attach or detach tagged CloudPilot data volumes on a stopped source PC. No root detach or disk deletion. The OS may require mounting. Never format a restored disk. |
| Restore | Select a completed CloudPilot snapshot to create a new data volume in the source zone. No live disk replacement or full system rollback. The panel lists up to 100 matching snapshots per response. |
| Open RDP | Opens the Windows Remote Desktop client on the computer running CloudPilot for a running Windows instance with public IPv4. Credentials are entered in the client. |
| Billing | On demand, requests linked-account month-to-date unblended costs from Cost Explorer and remaining Free Tier plan credits, if available. API fees may apply. Estimates can lag. No polling. |
| Stop timer | Schedules a local stop for 1–1440 minutes. Set 0 to cancel. The server must stay open, awake, connected and authenticated. Disconnect or exit cancels timers. A missed timer does not guarantee shutdown. Verify the stopped state in AWS. |
| Update IP | On explicit review, queries checkip.amazonaws.com. Requires an existing inbound TCP rule ID for one IPv4 /32 on port 3389 (Windows) or 22 (Linux) with description CloudPilot. Updates only after confirmation. Use a dedicated group. Changes affect every instance using it. |
| Theme and language | Toggle dark mode and Sinhala navigation. AWS identifiers, technical details and some confirmations remain in English. |

Preview tested with mocks and SDK parameter validation. No live changes tested. Use a trusted single-user computer. The local server is not designed for network exposure.

Additional IAM actions depend on features used. Examples include ec2:ModifyInstanceAttribute, ec2:DescribeSnapshots, ec2:CreateVolume, ec2:AttachVolume, ec2:DetachVolume, ec2:DescribeSecurityGroupRules, ec2:ModifySecurityGroupRules, ec2:DescribeVpcs, ec2:DescribeInstanceTypeOfferings, ec2:DescribeSubnets, ec2:DescribeSecurityGroups, ec2:DescribeKeyPairs, ce:GetCostAndUsage and freetier:GetAccountPlanState. Grant only required actions on intended resources.

## Fleet operations

Both Start and Stop stay on every visible PC. Clear filters restores hidden rows. In Live Control, Stop is available for running EBS-backed instances. Verify Stopped after each request. If a request fails or the status is unclear, check the EC2 console before retrying.

**New PC like this** requests one new instance from the original available single-disk AMI (Amazon, Canonical or your account). It reuses the source instance type, subnet, key name and security groups. Verify you still hold the private key. Check network exposure before enabling a public address. Launch does not replicate current files, user data, IAM instance profile or an Elastic IP. The encrypted gp3 root volume is deleted on termination. Compute, IP and disk charges may apply.

**Manage > Expand disk** accepts the **additional GiB** for an attached, non-shared gp2 or gp3 volume. For example, enter 10 on a 32 GiB disk to preview 42 GiB on that same disk. Use **New disk** for a separate volume. Take and verify a backup first. Increasing capacity may add costs and cannot be reversed in place. Check modification status, then [extend the guest partition and filesystem](https://docs.aws.amazon.com/ebs/latest/userguide/recognize-expanded-volume-linux.html). CloudPilot does not edit the guest OS.

Both operations require Live Control and a successful AWS permission dry run. Each confirmation expires after two minutes. Dry run does not guarantee available capacity, quota or success. Additional permissions may include ec2:DescribeImages, ec2:RunInstances, ec2:CreateTags, ec2:DescribeVolumes, ec2:ModifyVolume and access to the relevant encryption key. Scope permissions to intended resources.

Windows package users can extract the complete archive and run CloudPilot-Windows.cmd with Python 3.12 and current AWS CLI v2 installed. Choose 1 to install dependencies, 2 to sign in, 3 to view or 4 for live control. Option 5 opens a simulated demo.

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
- Rename updates the EC2 Name tag. **Back up disks** requests a multi-volume EBS snapshot set for one PC, including its boot volume. Quiesce applications first. Snapshot storage may incur charges. Verify completion in the EC2 console using the returned IDs. Restore creates a separate EBS volume. Deletion is outside this preview.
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

Persistent cloud schedules and billing alerts remain planned. No automatic software updates or native installers yet.
