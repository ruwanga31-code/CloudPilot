from provision import review, apply_plan
import controls
import pc_choices
import subprocess
import argparse, json, secrets, webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

class Fleet:
    def __init__(self, session, region, control=False):
        self.session, self.timers, self.events = session, {}, {}
        self.client = session.client("ec2", region_name=region)
        self.account = session.client("sts", region_name=region).get_caller_identity()["Account"]
        self.region, self.control = region, control

    def list(self, details=True):
        pages = self.client.get_paginator("describe_instances").paginate()
        result = []
        for page in pages:
            for group in page["Reservations"]:
                for i in group["Instances"]:
                    state = i["State"]["Name"]
                    if state == "terminated":
                        continue
                    name = next((t["Value"] for t in i.get("Tags", []) if t["Key"] == "Name"), "")
                    result.append(dict(id=i["InstanceId"], name=name or i["InstanceId"],
                        os=i.get("PlatformDetails","Linux/UNIX"), kind=i["InstanceType"],
                        timer=self.timers.get(i["InstanceId"], (None,))[0],
                        event=self.events.get(i["InstanceId"], ""),
                        zone=i.get("Placement", {}).get("AvailabilityZone", ""),
                        private=i.get("PrivateIpAddress", ""),
                        groups=[g["GroupId"] for g in i.get("SecurityGroups", [])],
                        disks=[b["Ebs"]["VolumeId"] for b in i.get("BlockDeviceMappings", []) if "Ebs" in b],
                        ip=i.get("PublicIpAddress",""), state=state,
                        ebs=i.get("RootDeviceType") == "ebs"))
        if details and result:
            self.hardware(result)
        return result

    def hardware(self, rows):
        types, disks = {}, {}
        for field, request, param, key, identifier, table in [
            ("kind", self.client.describe_instance_types, "InstanceTypes",
             "InstanceTypes", "InstanceType", types),
            ("disks", self.client.describe_volumes, "VolumeIds",
             "Volumes", "VolumeId", disks)
        ]:
            ids = sorted({item for row in rows for item in
                          ([row[field]] if field == "kind" else row[field])})
            for offset in range(0, len(ids), 50):
                try:
                    records = request(**{param: ids[offset:offset + 50]})[key]
                    table.update({record[identifier]: record for record in records})
                except Exception as exc:
                    # Optional metadata can be unavailable with narrow IAM policies.
                    print("Metadata unavailable", field, type(exc).__name__)
                    break
        for row in rows:
            info = types.get(row["kind"])
            if info:
                row["ram"] = info["MemoryInfo"]["SizeInMiB"] / 1024
                row["cpu"] = info["VCpuInfo"]["DefaultVCpus"]
            if all(v in disks for v in row["disks"]):
                row["storage"] = sum(disks[v]["Size"] for v in row["disks"])
                row["volumes"] = [
                    dict(id=v, size=disks[v]["Size"], kind=disks[v]["VolumeType"],
                         encrypted=disks[v]["Encrypted"]) for v in row["disks"]]

    def change(self, action, target, name=None):
        allowed = {"start": {"stopped"}, "stop": {"running"}, "reboot": {"running"},
                   "rename": {"running", "stopped"}, "snapshot": {"stopped", "running"}}
        if not self.control or action not in allowed:
            raise ValueError
        ids = target if isinstance(target, list) else [target]
        if not 1 <= len(ids) <= 20 or len(ids) != len(set(ids)):
            raise ValueError
        rows = {r["id"]: r for r in self.list(details=False)}
        for key in ids:
            row = rows.get(key)
            if not row or not row["ebs"] or row["state"] not in allowed[action]:
                raise ValueError
        if action in ("rename", "snapshot") and len(ids) != 1:
            raise ValueError
        if action == "rename":
            if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80 or not name.isprintable():
                raise ValueError
            self.client.create_tags(Resources=ids, Tags=[dict(Key="Name", Value=name.strip())])
        elif action == "snapshot":
            if not rows[ids[0]]["disks"]:
                raise ValueError
            response = self.client.create_snapshots(
                InstanceSpecification={"InstanceId": ids[0], "ExcludeBootVolume": False},
                Description="CloudPilot backup of " + ids[0])
            return {"snapshots": [item["SnapshotId"] for item in response["Snapshots"]]}
        else:
            fn = {"start": self.client.start_instances, "stop": self.client.stop_instances,
                  "reboot": self.client.reboot_instances}[action]
            fn(InstanceIds=ids)
        return {}

class Dashboard(HTTPServer):
    def service_actions(self):
        if self.fleet and self.fleet.timers:
            controls.tick(self.fleet)


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, data, mime="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", mime+"; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.end_headers()
        self.wfile.write(data.encode())

    def do_GET(self):
        if self.path != "/" or self.headers.get("Host") != self.server.host:
            return self.reply(403,"{}")
        f = self.server.fleet
        cfg = dict(token=self.server.token, account=f.account if f else "",
                   region=f.region if f else self.server.region, control=self.server.control,
                   profiles=self.server.profiles, regions=self.server.regions,
                   profile=self.server.profile)
        html = Path(__file__).with_name("CloudPilot.html").read_text(encoding="utf8")
        self.reply(200, html.replace("/*CONFIG*/null",json.dumps(cfg).replace("<","\\u003c")), "text/html")

    def do_POST(self):
        if (self.path != "/api" or self.headers.get("Host") != self.server.host
            or self.headers.get("Origin") != "http://"+self.server.host
            or self.headers.get("X-Session") != self.server.token):
            return self.reply(403,"{}")
        try:
            size = int(self.headers.get("Content-Length",0))
            if not 0 < size < 4096:
                raise ValueError
            req = json.loads(self.rfile.read(size))
            f = self.server.fleet
            server = self.server
            action = req["action"]
            if action in ("connect", "login"):
                profile, region = req["profile"], req["region"]
                if (f or profile not in server.profiles or region not in server.regions
                        or not profile or profile.startswith("-")):
                    raise ValueError
                if action == "login":
                    subprocess.run(["aws", "sso", "login", "--profile", profile],
                                   check=True, timeout=180)
                new = Fleet(server.session(profile_name=profile), region, server.control)
                data = new.list()
                server.fleet, server.profile, server.region = new, profile, region
                server.token = secrets.token_hex(32)
                return self.reply(200, json.dumps(dict(account=new.account, token=server.token, pcs=data)))
            if action == "disconnect":
                server.fleet = None
                server.token = secrets.token_hex(32)
                return self.reply(200, json.dumps(dict(token=server.token)))
            if not f:
                raise ValueError
            if action == "list":
                return self.reply(200,json.dumps(f.list()))
            if action == "choices":
                result = pc_choices.catalogue(f)
            elif action == "costs":
                result = controls.costs(f)
            elif action == "timer":
                result = controls.schedule(f,req["id"],req["minutes"])
            elif action == "rdp":
                result = controls.rdp(f,req["id"],req["address"])
            elif action == "inventory":
                key = req["id"]
                controls.instance(f,key)
                disks = f.client.describe_volumes(Filters=[dict(Name="tag:CloudPilotSource",Values=[key])])
                snaps = f.client.describe_snapshots(OwnerIds=["self"], Filters=[
                    dict(Name="description",Values=["CloudPilot backup of "+key])],MaxResults=100)
                result = dict(disks=[dict(id=v["VolumeId"],size=v["Size"],state=v["State"]) for v in disks["Volumes"]],
                    snapshots=[dict(id=v["SnapshotId"],size=v["VolumeSize"],state=v["State"],
                                    source=v["VolumeId"],date=str(v["StartTime"])) for v in snaps["Snapshots"]])
            elif action == "review":
                result = review(f, req["plan"])
            elif action == "apply":
                result = apply_plan(f, req["ticket"])
            else:
                result = f.change(action, req["id"], req.get("name"))
            self.reply(200, json.dumps(result))
        except Exception as e:
            print(type(e).__name__)
            code = getattr(e, "response", {}).get("Error", {}).get("Code", type(e).__name__)
            message = str(e) if type(e) is ValueError and e.args else code
            self.reply(400, json.dumps({"error": message[:160]}))

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--profile")
    p.add_argument("--region", default="ap-south-1")
    p.add_argument("--control", action="store_true")
    p.add_argument("--demo", action="store_true")
    args = p.parse_args()
    if args.demo:
        webbrowser.open(Path(__file__).with_name("CloudPilot.html").resolve().as_uri())
    else:
        import boto3
        with Dashboard(("127.0.0.1",0), Handler) as s:
            s.session = boto3.Session
            base = s.session()
            s.profiles = sorted(base.available_profiles)
            s.regions = sorted(base.get_available_regions("ec2"))
            s.profile, s.region, s.control = args.profile or "", args.region, args.control
            s.fleet = Fleet(s.session(profile_name=args.profile), args.region, args.control) if args.profile else None
            s.host = "127.0.0.1:"+str(s.server_port)
            s.token = secrets.token_hex(32)
            print("http://"+s.host, "Press Ctrl+C to exit")
            webbrowser.open("http://"+s.host)
            s.serve_forever()
