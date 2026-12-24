"""Reviewed EC2 provisioning. No AWS writes during preview."""
from controls import build
import secrets
import time


def plan(fleet, data):
    if not fleet.control:
        raise PermissionError()
    if data["op"] not in ("grow","create"):
        return build(fleet,data)
    ec2 = fleet.client
    source = data["source"]
    found = ec2.describe_instances(InstanceIds=[source])["Reservations"][0]["Instances"][0]
    if (found["InstanceId"] != source or found["State"]["Name"] not in ("running", "stopped")
            or found.get("RootDeviceType") != "ebs"):
        raise ValueError("Refresh the PC list.")
    size = data["size"]
    if type(size) is not int or size < 1:
        raise ValueError("Enter a whole number of GiB.")
    if data["op"] == "grow":
        if "increase" in data and (type(data["increase"]) is not int or data["increase"] < 1
                or type(data["old"]) is not int or data["old"] + data["increase"] != size):
            raise ValueError("Check the amount to add.")
        vid = data["volume"]
        if not any(m.get("Ebs", {}).get("VolumeId") == vid for m in found["BlockDeviceMappings"]):
            raise ValueError("Disk is no longer attached.")
        v = ec2.describe_volumes(VolumeIds=[vid])["Volumes"][0]
        if (len(v["Attachments"]) != 1 or v["Attachments"][0]["InstanceId"] != source
                or v["Attachments"][0]["State"] != "attached" or v["Size"] != data["old"]):
            raise ValueError("Disk changed or shared. Refresh first.")
        if not v["Size"] < size <= 16384 or v["VolumeType"] not in ("gp3", "gp2"):
            raise ValueError("Grow only. Select a gp2 or gp3 disk up to 16384 GiB.")
        return ("modify_volume", dict(VolumeId=vid, Size=size),
                f'{vid} / {v["VolumeType"]} / {v["Size"]} to {size} GiB (+{size-v["Size"]} GiB on this disk)\n'
                'Storage charges may increase. Cannot shrink in place. Verify your backup first. '
                'Extend the partition and filesystem inside the OS afterwards.')
    if data["op"] != "create":
        raise ValueError("Unsupported action.")
    name = data["name"].strip()
    if not name.isprintable() or not 1 <= len(name) <= 80 or size > 16384:
        raise ValueError("Enter a PC name and a valid disk size.")
    if not found.get("KeyName") or not found.get("SubnetId") or not found.get("SecurityGroups"):
        raise ValueError("Choose a PC with a key pair, subnet and security group.")
    images = ec2.describe_images(ImageIds=[found["ImageId"]],
                                 Owners=["amazon", "099720109477", "self"])["Images"]
    if not images or images[0]["State"] != "available":
        raise ValueError("Original AMI unavailable or unsupported. Use the EC2 launch wizard.")
    image = images[0]
    root = image["RootDeviceName"]
    mappings = image["BlockDeviceMappings"]
    if len(mappings) != 1 or mappings[0]["DeviceName"] != root or "Ebs" not in mappings[0]:
        raise ValueError("Only single-disk EBS images are supported.")
    minimum = mappings[0]["Ebs"].get("VolumeSize", 1)
    if size < minimum:
        raise ValueError(f"Minimum size for this image is {minimum} GiB.")
    groups = sorted(g["GroupId"] for g in found["SecurityGroups"])
    key = found["KeyName"]
    params = dict(ImageId=found["ImageId"], InstanceType=found["InstanceType"],
                  KeyName=key, MinCount=1, MaxCount=1,
                  NetworkInterfaces=[dict(DeviceIndex=0, SubnetId=found["SubnetId"],
                                          Groups=groups, AssociatePublicIpAddress=data.get("public") is True)],
                  MetadataOptions={"HttpTokens": "required"},
                  BlockDeviceMappings=[dict(DeviceName=root, Ebs=dict(
                      VolumeType="gp3", VolumeSize=size, Encrypted=True, DeleteOnTermination=True))],
                  TagSpecifications=[dict(ResourceType="instance", Tags=[dict(Key="Name", Value=name)])])
    return ("run_instances", params,
            f'{name} / {found["InstanceType"]} / {size} GiB encrypted gp3\n'
            f'AMI {found["ImageId"]} / {image.get("Name","")}\n'
            f'Subnet {found["SubnetId"]} / Key {key}\nGroups {", ".join(groups)}\n'
            f'Public IPv4: {data.get("public") is True}. Verify inbound rules and key access.\n'
            'Launches ONE billable PC from the original image, without current files, user data or IAM role. '
            'Root disk is deleted on termination.')


def review(fleet, data):
    fleet.pending = None
    method, params, summary = plan(fleet, data)
    try:
        getattr(fleet.client, method)(DryRun=True, **params)
    except Exception as exc:
        if getattr(exc, "response", {}).get("Error", {}).get("Code") != "DryRunOperation":
            raise
    else:
        raise ValueError("Could not verify AWS dry run.")
    token = secrets.token_hex(24)
    fleet.pending = (token, time.monotonic(), data, method, params)
    return dict(ticket=token, summary=summary)


def apply_plan(fleet, ticket):
    pending = getattr(fleet, "pending", None)
    fleet.pending = None
    if not fleet.control or not pending or ticket != pending[0] or time.monotonic()-pending[1] > 120:
        raise ValueError("Review the request again.")
    token, _, data, method, params = pending
    if plan(fleet, data)[:2] != (method, params):
        raise ValueError("Configuration changed. Refresh and review.")
    if method == "run_instances":
        result = fleet.client.run_instances(ClientToken=token, **params)
        return dict(message="Launch requested: " + result["Instances"][0]["InstanceId"])
    if method == "create_volume":
        volume = fleet.client.create_volume(ClientToken=token, **params)
        return dict(message="New disk: " + volume["VolumeId"] + ". Wait for available, then attach.")
    if method != "modify_volume":
        getattr(fleet.client,method)(**params)
        return dict(message="Request accepted: " + method + ". Refresh to verify.")
    fleet.client.modify_volume(**params)
    return dict(message="Resize requested: " + params["VolumeId"] +
                ". Check progress in EC2 Volumes. Extend the guest filesystem after resizing.")

