"""Read-only launch options for the connected region."""
from fnmatch import fnmatchcase

FAMILIES = {
    "Windows Server 2025": "Windows_Server-2025-English-Full-Base-*",
    "Windows Server 2022": "Windows_Server-2022-English-Full-Base-*",
    "Windows Server 2019": "Windows_Server-2019-English-Full-Base-*",
    "Amazon Linux 2023": "al2023-ami-2023.*-kernel-*-x86_64",
    "Ubuntu 24.04 LTS": "ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*",
    "Ubuntu 22.04 LTS": "ubuntu/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-*",
}


def collect(c, op, key, **kwargs):
    items = []
    while True:
        page = getattr(c, op)(**kwargs)
        items.extend(page[key])
        if not page.get("NextToken"):
            return items
        kwargs["NextToken"] = page["NextToken"]


def label(row):
    return next((t["Value"] for t in row.get("Tags", []) if t["Key"] == "Name"), "")


def root(image):
    disks = [m for m in image["BlockDeviceMappings"] if "Ebs" in m]
    if len(disks) != 1 or disks[0].get("DeviceName", image["RootDeviceName"]) != image["RootDeviceName"]:
        return None
    return disks[0]["Ebs"]


def images(c):
    base = [dict(Name=k, Values=[v]) for k, v in [
        ("architecture", "x86_64"), ("state", "available"),
        ("root-device-type", "ebs"), ("virtualization-type", "hvm")]]
    result = []
    for owner in ["amazon", "099720109477", "self"]:
        filters = base[:]
        if owner != "self":
            patterns = [v for k,v in FAMILIES.items() if k.startswith("Ubuntu") == (owner=="099720109477")]
            filters.append(dict(Name="name", Values=patterns))
        rows = collect(c,"describe_images","Images",Owners=[owner],Filters=filters)
        seen = set()
        for im in sorted(rows,key=lambda x:x.get("CreationDate",""),reverse=True):
            disk = root(im)
            if disk is None:
                continue
            name = im.get("Name",im["ImageId"])
            family = "My AMIs" if owner=="self" else next(
                (k for k,v in FAMILIES.items() if fnmatchcase(name,v)), None)
            if not family or im["ImageId"] in seen:
                continue
            seen.add(im["ImageId"])
            result.append(dict(id=im["ImageId"],family=family,name=name,
                date=im.get("CreationDate","")[:10],windows=im.get("Platform")=="windows"
                or family.startswith("Windows"),minimum=disk.get("VolumeSize",1)))
    return result


def catalogue(f):
    c=f.client
    result=dict(region=f.region, warnings=[])
    def read(name, fn):
        try:
            result[name]=fn()
        except Exception as err:
            result[name]=[]
            code=getattr(err,"response",{}).get("Error",{}).get("Code",type(err).__name__)
            result["warnings"].append(name+" / "+code)
    read("vpcs",lambda:[dict(id=v["VpcId"],name=label(v),cidr=v.get("CidrBlock",""),default=v.get("IsDefault",False))
        for v in collect(c,"describe_vpcs","Vpcs") if v["State"]=="available"])
    read("subnets",lambda:[dict(id=v["SubnetId"],name=label(v),vpc=v["VpcId"],zone=v["AvailabilityZone"],
        cidr=v.get("CidrBlock",""),free=v["AvailableIpAddressCount"]) for v in collect(c,"describe_subnets","Subnets")
        if v["State"]=="available" and v["AvailableIpAddressCount"]>0 and not v.get("Ipv6Native")])
    read("groups",lambda:[dict(id=v["GroupId"],name=v["GroupName"],vpc=v["VpcId"])
        for v in collect(c,"describe_security_groups","SecurityGroups") if "VpcId" in v])
    read("keys",lambda:[dict(name=v["KeyName"],type=v.get("KeyType","rsa"))
        for v in collect(c,"describe_key_pairs","KeyPairs")])
    read("images",lambda:images(c))
    read("types",lambda:[dict(id=v["InstanceType"],cpu=v["VCpuInfo"]["DefaultVCpus"],
        ram=v["MemoryInfo"]["SizeInMiB"]/1024) for v in collect(c,"describe_instance_types","InstanceTypes",
        Filters=[dict(Name="processor-info.supported-architecture",Values=["x86_64"]),
                 dict(Name="bare-metal",Values=["false"])])
        if "on-demand" in v["SupportedUsageClasses"] and "ebs" in v["SupportedRootDeviceTypes"]])
    read("offers",lambda:[[v["Location"],v["InstanceType"]] for v in collect(c,
        "describe_instance_type_offerings","InstanceTypeOfferings",LocationType="availability-zone")])
    return result

