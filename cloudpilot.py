import subprocess
import argparse, json, secrets, webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

class Fleet:
    def __init__(self, session, region, control=False):
        self.client = session.client("ec2", region_name=region)
        self.account = session.client("sts", region_name=region).get_caller_identity()["Account"]
        self.region, self.control = region, control

    def list(self):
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
                        ip=i.get("PublicIpAddress",""), state=state,
                        ebs=i.get("RootDeviceType") == "ebs"))
        return result

    def change(self, action, target):
        if not self.control or action not in ("start", "stop"):
            raise ValueError
        expected = "stopped" if action == "start" else "running"
        if not any(i["id"] == target and i["ebs"] and i["state"] == expected for i in self.list()):
            raise ValueError
        fn = self.client.start_instances if action == "start" else self.client.stop_instances
        fn(InstanceIds=[target])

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
            if not 0 < size < 512:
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
            f.change(req["action"],req["id"])
            self.reply(200,"{}")
        except Exception as e:
            print(type(e).__name__)
            self.reply(400,"{}")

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
        with HTTPServer(("127.0.0.1",0), Handler) as s:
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
