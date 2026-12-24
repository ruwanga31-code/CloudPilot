import unittest
from unittest.mock import Mock, patch
from controls import build, costs, schedule, tick
from provision import plan, review, apply_plan
from test_provision import dry


class Tools(unittest.TestCase):
    def setUp(self):
        self.f=Mock(control=True,timers={},events={},account="000000000000")
        self.c=self.f.client
        self.row=dict(InstanceId="i-test",Placement=dict(AvailabilityZone="ap-south-1a"),
                      RootDeviceType="ebs",RootDeviceName="/dev/sda1",LaunchTime=1,
                      State=dict(Name="stopped"),Architecture="x86_64",InstanceType="t3.medium",
                      SecurityGroups=[dict(GroupId="sg-test")])
        self.c.describe_instances.return_value=dict(Reservations=[dict(Instances=[self.row])])
        self.c.describe_instance_types.return_value=dict(InstanceTypes=[dict(
            ProcessorInfo=dict(SupportedArchitectures=["x86_64"]),
            VCpuInfo=dict(DefaultVCpus=2),MemoryInfo=dict(SizeInMiB=8192))])
        self.c.describe_images.return_value=dict(Images=[dict(State="available",Name="Demo",
            Architecture="x86_64",RootDeviceName="/dev/sda1",BlockDeviceMappings=[dict(Ebs=dict(VolumeSize=30))])])
        self.c.describe_key_pairs.return_value=dict(KeyPairs=[dict(KeyType="rsa")])
        self.c.describe_subnets.return_value=dict(Subnets=[dict(VpcId="vpc-test")])
        self.c.describe_security_groups.return_value=dict(SecurityGroups=[dict(VpcId="vpc-test")])
        self.vol=dict(VolumeId="vol-test",AvailabilityZone="ap-south-1a",State="available",
                      Tags=[dict(Key="CloudPilotSource",Value="i-test")])
        self.c.describe_volumes.return_value=dict(Volumes=[self.vol])
        self.c.describe_snapshots.return_value=dict(Snapshots=[dict(SnapshotId="snap-test",
            OwnerId=self.f.account,State="completed",VolumeSize=32)])
        self.rule=dict(GroupId="sg-test",IsEgress=False,IpProtocol="tcp",FromPort=22,ToPort=22,
                       CidrIpv4="192.0.2.1/32",Description="CloudPilot")
        self.c.describe_security_group_rules.return_value=dict(SecurityGroupRules=[self.rule])
        self.data=dict(source="i-test",kind="t3.large",name="Work",key="demo",subnet="subnet-demo",
            group="sg-test",ami="ami-test",size=64,volume="vol-test",device="/dev/sdf",
            snapshot="snap-test",rule="sgr-demo")

    def test_choices(self):
        from pc_choices import collect, images
        self.c.describe_vpcs.side_effect=[dict(Vpcs=[1],NextToken="next"),dict(Vpcs=[2])]
        self.assertEqual(collect(self.c,"describe_vpcs","Vpcs"),[1,2])
        im=self.c.describe_images.return_value["Images"][0]
        im.update(ImageId="ami-test",Name="Windows_Server-2022-English-Full-Base-2026",Platform="windows")
        im["BlockDeviceMappings"].append(dict(VirtualName="ephemeral0"))
        self.assertEqual(images(self.c)[0]["minimum"],30)
        d=dict(self.data,op="custom",protect=True,keep=True,storage="gp2")
        _,p,_=plan(self.f,d)
        self.assertTrue(p["DisableApiTermination"])
        self.assertFalse(p["BlockDeviceMappings"][0]["Ebs"]["DeleteOnTermination"])
        self.assertEqual(p["BlockDeviceMappings"][0]["Ebs"]["VolumeType"],"gp2")
        for k in [dict(vpc="bad"),dict(storage="other"),dict(size=29)]:
            with self.assertRaises(ValueError):
                plan(self.f, dict(d,**k))
        self.c.describe_key_pairs.return_value=dict(KeyPairs=[dict(KeyType="ed25519")])
        with self.assertRaises(ValueError):
            plan(self.f,d)

    def test_type(self):
        self.c.modify_instance_attribute.side_effect=dry
        t=review(self.f,dict(self.data,op="type"))["ticket"]
        apply_plan(self.f,t)
        self.c.modify_instance_attribute.assert_called_with(InstanceId="i-test",InstanceType=dict(Value="t3.large"))
        self.row["State"]["Name"]="running"
        with self.assertRaises(ValueError):
            plan(self.f,dict(self.data,op="type"))

    def test_timer(self):
        self.row["State"]["Name"]="running"
        with patch("controls.time.time",return_value=100):
            schedule(self.f,"i-test",1)
        with patch("controls.time.time",return_value=161):
            tick(self.f)
            tick(self.f)
        self.f.change.assert_called_once_with("stop",["i-test"])

    def test_stale_timer(self):
        self.row["State"]["Name"]="running"
        schedule(self.f,"i-test",1)
        self.f.timers["i-test"]=(0,1)
        tick(self.f)
        self.f.change.assert_not_called()

    def test_readonly(self):
        self.f.control=False
        with self.assertRaises(ValueError):
            schedule(self.f,"i-test",1)
        for op in ("custom","ip","disk","restore","attach","detach","type"):
            with self.assertRaises(PermissionError):
                plan(self.f,dict(self.data,op=op))

    def test_disk_guards(self):
        self.vol.update(Attachments=[dict(InstanceId="i-test",Device="/dev/sda1")],State="in-use")
        with self.assertRaises(ValueError):
            build(self.f,dict(self.data,op="detach"))
        self.vol["Tags"]=[]
        with self.assertRaises(ValueError):
            build(self.f,dict(self.data,op="attach"))

    def test_ip_scope(self):
        with patch("controls.public_ip",return_value="192.0.2.4/32"):
            params=build(self.f,dict(self.data,op="ip"))[1]
            self.assertEqual(params["SecurityGroupRules"][0]["SecurityGroupRule"]["CidrIpv4"],"192.0.2.4/32")
            self.rule["Description"]="shared"
            with self.assertRaises(ValueError):
                build(self.f,dict(self.data,op="ip"))

    def test_billing(self):
        api=self.f.session.client.return_value
        api.get_account_plan_state.return_value=dict(accountPlanRemainingCredits=dict(amount=20,unit="USD"))
        api.get_cost_and_usage.side_effect=PermissionError()
        self.assertEqual(costs(self.f)["credits"],"20.00 USD")
        self.assertIn("Unavailable",costs(self.f)["cost"])

    def test_inputs(self):
        try:
            from botocore.session import get_session
            from botocore.validate import validate_parameters
        except ImportError:
            self.skipTest("Install boto3 for SDK validation")
        model=get_session().get_service_model("ec2")
        with patch("controls.public_ip",return_value="192.0.2.4/32"):
            for op in ("custom","type","disk","restore","attach","ip","detach"):
                if op=="detach":
                    self.vol.update(State="in-use",Attachments=[dict(Device="/dev/sdf",InstanceId="i-test")])
                method,args,_=plan(self.f,dict(self.data,op=op))
                shape=model.operation_model("".join(i.title() for i in method.split("_"))).input_shape
                validate_parameters(dict(args,DryRun=True),shape)

