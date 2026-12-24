"""Local session tools and validated EC2 request builders."""
import datetime as dt
import pc_choices
import ipaddress
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path


def costs(fleet):
    today = dt.datetime.now(dt.timezone.utc).date()
    result = {}
    try:
        reply = fleet.session.client("ce", region_name="us-east-1").get_cost_and_usage(
            TimePeriod=dict(Start=str(today.replace(day=1)), End=str(today + dt.timedelta(days=1))),
            Granularity="MONTHLY", Metrics=["UnblendedCost"],
            Filter=dict(Dimensions=dict(Key="LINKED_ACCOUNT", Values=[fleet.account])))
        value = reply["ResultsByTime"][0]["Total"]["UnblendedCost"]
        result["cost"] = f'{float(value["Amount"]):.2f} {value["Unit"]}'
    except Exception as exc:
        result["cost"] = "Unavailable / " + type(exc).__name__
    try:
        plan = fleet.session.client("freetier", region_name="us-east-1").get_account_plan_state()
        value = plan["accountPlanRemainingCredits"]
        result["credits"] = f'{value["amount"]:.2f} {value["unit"]}'
    except Exception as exc:
        result["credits"] = "Unavailable / " + type(exc).__name__
    return result


def instance(f, key):
    row = f.client.describe_instances(InstanceIds=[key])["Reservations"][0]["Instances"][0]
    if row["InstanceId"] != key or row["State"]["Name"] not in ("running", "stopped"):
        raise ValueError("Refresh the PC list.")
    return row


def rdp(f, key, address):
    row = instance(f, key)
    ip = ipaddress.IPv4Address(address)
    if (os.name != "nt" or row.get("Platform") != "windows" or not ip.is_global
            or row.get("PublicIpAddress") != str(ip) or row["State"]["Name"] != "running"):
        raise ValueError("Check Windows PC state and public IP. Refresh before connecting.")
    subprocess.Popen([str(Path(os.environ["SystemRoot"]) / "System32" / "mstsc.exe"),
                      "/v:" + str(ip), "/prompt"])
    return {}


def schedule(f, key, minutes):
    if not f.control or type(minutes) is not int or not 0 <= minutes <= 1440:
        raise ValueError("Choose 1 to 1440 minutes or zero to cancel.")
    if not minutes:
        f.timers.pop(key, None)
        f.events.pop(key, None)
        return {}
    row = instance(f, key)
    if row["State"]["Name"] != "running" or row.get("RootDeviceType") != "ebs":
        raise ValueError("Select a running EBS PC.")
    f.timers[key] = (time.time() + minutes*60, row["LaunchTime"])
    f.events.pop(key, None)
    return {}


def tick(f):
    for key, (deadline, launch) in list(f.timers.items()):
        if time.time() < deadline:
            continue
        del f.timers[key]
        try:
            row = instance(f, key)
            if row["State"]["Name"] != "running" or row["LaunchTime"] != launch or time.time()-deadline > 300:
                raise ValueError()
            f.change("stop", [key])
            f.events[key] = "Timer sent Stop. Verify state."
        except Exception:
            f.events[key] = "Timer missed or failed. Verify in AWS."


def public_ip():
    with urllib.request.urlopen("https://checkip.amazonaws.com/", timeout=6) as res:
        ip = ipaddress.IPv4Address(res.read(64).decode().strip())
    if not ip.is_global:
        raise ValueError("No public IPv4 detected.")
    return str(ip) + "/32"


def build(f, d):
    ec2 = f.client
    op = d["op"]
    if op == "custom":
        image = ec2.describe_images(ImageIds=[d["ami"]], Owners=["amazon", "099720109477", "self"])["Images"][0]
        name = d["name"].strip()
        size = d["size"]
        disk = pc_choices.root(image)
        if (not name.isprintable() or not 1 <= len(name) <= 80 or disk is None
                or image["State"] != "available" or image["Architecture"] != "x86_64"
                or type(size) is not int
                or not disk.get("VolumeSize", 1) <= size <= 16384):
            raise ValueError("Use an available x86-64 single EBS image and valid disk size.")
        group = ec2.describe_security_groups(GroupIds=[d["group"]])["SecurityGroups"][0]
        subnet = ec2.describe_subnets(SubnetIds=[d["subnet"]])["Subnets"][0]
        if group["VpcId"] != subnet["VpcId"] or not d["key"]:
            raise ValueError("Check the VPC and key.")
        if d.get("vpc",group["VpcId"]) != group["VpcId"] or d.get("zone") != subnet.get("AvailabilityZone"):
            raise ValueError("Network changed. Select your subnet again.")
        keys = ec2.describe_key_pairs(KeyNames=[d["key"]])["KeyPairs"]
        if image.get("Platform") == "windows" and keys[0].get("KeyType") != "rsa":
            raise ValueError("Choose an RSA key for Windows.")
        storage = d.get("storage","gp3")
        if storage not in ("gp3","gp2"):
            raise ValueError("Choose a gp2 or gp3 disk.")
        keep, protect = d.get("keep") is True, d.get("protect") is True
        kind = d["kind"]
        spec = ec2.describe_instance_types(InstanceTypes=[kind])["InstanceTypes"][0]
        if "x86_64" not in spec["ProcessorInfo"]["SupportedArchitectures"]:
            raise ValueError("Choose an x86-64 instance type.")
        params = dict(DisableApiTermination=protect, MinCount=1, MaxCount=1, KeyName=d["key"], InstanceType=kind, ImageId=d["ami"],
            NetworkInterfaces=[dict(DeviceIndex=0, SubnetId=d["subnet"], Groups=[d["group"]],
                                    AssociatePublicIpAddress=d.get("public") is True)],
            MetadataOptions={"HttpTokens":"required"},
            BlockDeviceMappings=[dict(DeviceName=image["RootDeviceName"], Ebs=dict(
                VolumeType=storage, VolumeSize=size, Encrypted=True, DeleteOnTermination=not keep))],
            TagSpecifications=[dict(ResourceType="instance",Tags=[dict(Key="Name",Value=name)])])
        return "run_instances", params, (
            f'Launch 1 billable PC: {name} / {kind} / {size} GiB {storage}\n'
            f'{image["Name"]} / {d["ami"]}\n{d["key"]} / {d["subnet"]} / {d["group"]}\n'
            f'Public IPv4: {bool(d.get("public"))}. Check access rules. \nKeep root on termination: {keep}. Termination protection: {protect}.')
    key = d["source"]
    row = instance(f, key)
    zone = row["Placement"]["AvailabilityZone"]
    if op == "type":
        if row["State"]["Name"] != "stopped":
            raise ValueError("Stop the PC first.")
        kind = d["kind"]
        spec = ec2.describe_instance_types(InstanceTypes=[kind])["InstanceTypes"][0]
        if row["Architecture"] not in spec["ProcessorInfo"]["SupportedArchitectures"]:
            raise ValueError("Incompatible CPU architecture.")
        return "modify_instance_attribute", dict(InstanceId=key, InstanceType=dict(Value=kind)), (
            f'{row["InstanceType"]} to {kind} / {spec["VCpuInfo"]["DefaultVCpus"]} vCPU / '
            f'{spec["MemoryInfo"]["SizeInMiB"]/1024:g} GiB. Check compatibility and pricing before starting.')
    if op in ("disk","restore"):
        params = dict(AvailabilityZone=zone, Encrypted=True, VolumeType="gp3",
            TagSpecifications=[dict(ResourceType="volume",Tags=[dict(Key="CloudPilotSource",Value=key)])])
        if op == "restore":
            snap = ec2.describe_snapshots(SnapshotIds=[d["snapshot"]],OwnerIds=["self"])["Snapshots"][0]
            if snap["State"] != "completed" or snap["OwnerId"] != f.account:
                raise ValueError("Choose a completed snapshot you own.")
            params.update(SnapshotId=snap["SnapshotId"], Size=snap["VolumeSize"])
        else:
            if type(d["size"]) is not int or not 1 <= d["size"] <= 16384:
                raise ValueError("Choose 1 to 16384 GiB.")
            params["Size"] = d["size"]
        return "create_volume", params, (
            f'Create a billable {params["Size"]} GiB gp3 disk in {zone} from '
            f'{params.get("SnapshotId","blank storage")}. Attach separately. Existing disks stay intact.')
    if op in ("attach","detach"):
        v = ec2.describe_volumes(VolumeIds=[d["volume"]])["Volumes"][0]
        if (row["State"]["Name"] != "stopped" or v["AvailabilityZone"] != zone or not any(
                t["Key"]=="CloudPilotSource" and t["Value"]==key for t in v.get("Tags",[]))):
            raise ValueError("Use a stopped PC and its CloudPilot data disk in the same zone.")
        params = dict(InstanceId=key, VolumeId=v["VolumeId"])
        if op == "attach" and v["State"]=="available" and re.fullmatch(r"/dev/sd[f-p]", d["device"]):
            params["Device"]=d["device"]
            return "attach_volume",params,f'Attach {v["VolumeId"]} at {d["device"]}. Check OS disk layout.'
        if (op=="detach" and len(v["Attachments"])==1 and v["Attachments"][0]["InstanceId"]==key
                and v["Attachments"][0]["Device"]!=row["RootDeviceName"]):
            return "detach_volume",params,f'Detach {v["VolumeId"]}. Storage charges continue.'
        raise ValueError("Check volume state and device name. Root disks cannot be detached.")
    if op == "ip":
        rule = ec2.describe_security_group_rules(SecurityGroupRuleIds=[d["rule"]])["SecurityGroupRules"][0]
        port = 3389 if row.get("Platform")=="windows" else 22
        if (rule["GroupId"] not in [v["GroupId"] for v in row["SecurityGroups"]] or rule["IsEgress"]
                or rule["IpProtocol"]!="tcp" or rule.get("FromPort")!=port or rule.get("ToPort")!=port
                or not rule.get("CidrIpv4","").endswith("/32") or rule.get("Description")!="CloudPilot"):
            raise ValueError("Requires a dedicated CloudPilot rule, TCP RDP/SSH, single IPv4 /32.")
        addr=public_ip()
        params=dict(GroupId=rule["GroupId"],SecurityGroupRules=[dict(SecurityGroupRuleId=d["rule"],
            SecurityGroupRule=dict(IpProtocol="tcp",FromPort=port,ToPort=port,CidrIpv4=addr,Description="CloudPilot"))])
        return "modify_security_group_rules",params,(
            f'{rule["GroupId"]} / {d["rule"]} / TCP {port}: {rule["CidrIpv4"]} to {addr}. '
            'Affects all PCs sharing this group and may interrupt access.')
    raise ValueError("Unknown operation.")

